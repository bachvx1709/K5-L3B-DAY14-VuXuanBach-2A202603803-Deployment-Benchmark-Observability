# Day 14 Lab — Mission Answers

> **Họ và tên:** Vũ Xuân Bách  
> **MSSV:** 2A202603803  
> **Lớp:** K5-L3B  

---

## Part 1: Localhost vs Production (CP1)

### Exercise 1.1: Anti-patterns tìm thấy trong `01-localhost-vs-production/develop/app.py`
*(Liệt kê ít nhất 5 vấn đề, kèm dòng code minh họa mà `production/app.py` đã sửa)*

1. **Hardcode secrets (API key & Database URL) trực tiếp trong code:**
   - `develop/app.py` (dòng 17–18): `OPENAI_API_KEY = "sk-hardcoded-fake-key-never-do-this"` và `DATABASE_URL = "postgresql://admin:password123@localhost:5432/mydb"`
   - `production/config.py` (dòng 27, 32, 42–43) sửa thành: Đọc từ biến môi trường qua `os.getenv("OPENAI_API_KEY", "")`, `os.getenv("AGENT_API_KEY", "")` và kiểm tra fail-fast trong `validate()`.
2. **Hardcode cấu hình ứng dụng (không quản lý config tập trung qua env):**
   - `develop/app.py` (dòng 21–22): `DEBUG = True`, `MAX_TOKENS = 500`
   - `production/config.py` (dòng 14–29) sửa thành: Gom vào dataclass `Settings`, đọc toàn bộ từ `os.getenv(...)` (như `DEBUG`, `MAX_TOKENS`, `ENVIRONMENT`) để đổi cấu hình giữa dev/staging/prod mà không phải sửa code.
3. **Dùng `print()` thay cho structured logging và làm lộ secret ra log:**
   - `develop/app.py` (dòng 33–34, 38): `print(f"[DEBUG] Using key: {OPENAI_API_KEY}")`
   - `production/app.py` (dòng 28–32, 111–122) sửa thành: Dùng `logging` với format JSON (`{"time":...,"level":...,"msg":...}`) và chỉ log metadata (`question_length`, `client_ip`), tuyệt đối không log secrets.
4. **Không có Health Check & Readiness endpoint:**
   - `develop/app.py` (dòng 42–43): Không có `/health` hay `/ready`, nên cloud/load balancer không biết khi nào app crash hoặc chưa sẵn sàng.
   - `production/app.py` (dòng 135–161) sửa thành: Bổ sung `GET /health` (liveness probe) và `GET /ready` (readiness probe trả 503 nếu chưa sẵn sàng).
5. **Bind cứng `host="localhost"`, `port=8000` và bật `reload=True`:**
   - `develop/app.py` (dòng 49–54): `uvicorn.run("app:app", host="localhost", port=8000, reload=True)` — `localhost` khiến bên ngoài container không gọi vào được, cứng `port` xung đột với cloud (`PORT`), `reload=True` gây tốn tài nguyên và không an toàn ở production.
   - `production/app.py` (dòng 194–199) sửa thành: `host=settings.host` (mặc định `0.0.0.0`), `port=settings.port` (đọc từ env `PORT`), `reload=settings.debug`.
6. **Không có cơ chế Graceful Shutdown:**
   - `develop/app.py`: Tắt đột ngột, dễ cắt ngang request đang xử lý của người dùng.
   - `production/app.py` (dòng 39–68, 180–189) sửa thành: Dùng FastAPI `lifespan` (đặt `is_ready = False` và chờ request đang chạy hoàn thành trước khi tắt) kết hợp bắt tín hiệu `SIGTERM` (`signal.signal(signal.SIGTERM, handle_sigterm)`).

### Exercise 1.2: Kết quả gọi bản `develop`
```bash
curl -i -X POST "http://localhost:8000/ask?question=Hello"
```
```http
HTTP/1.1 200 OK
date: Thu, 26 Nov 2026 08:01:12 GMT
server: uvicorn
content-length: 103
content-type: application/json

{"answer":"Tôi là AI agent được deploy lên cloud. Câu hỏi của bạn đã được nhận."}
```

### Exercise 1.3: Bảng so sánh Develop vs Production

| Tiêu chí | Develop (`develop/app.py`) | Production (`production/app.py`) | Tại sao quan trọng? |
|----------|----------------------------|----------------------------------|---------------------|
| Config & Secrets | Hardcode `OPENAI_API_KEY`, `DATABASE_URL`, `DEBUG`, `MAX_TOKENS` trực tiếp trong code | Đọc từ biến môi trường qua `Settings` (`config.py`) + file `.env` | Tránh lộ secret khi push lên Git; dễ đổi cấu hình giữa dev/staging/prod mà không sửa code; fail-fast nếu thiếu key ở production |
| Host & Port | Cứng `host="localhost"`, `port=8000`, `reload=True` | `host=0.0.0.0`, `port` đọc từ `PORT` env var, `reload` theo `DEBUG` | `0.0.0.0` mới nhận kết nối từ ngoài container/cloud; `PORT` động tương thích Railway/Render; tắt `reload` để ổn định và tiết kiệm CPU |
| Logging | Dùng `print()` tự do, in cả `OPENAI_API_KEY` ra console | Dùng `logging` format JSON, chỉ log metadata (`question_length`, `client_ip`), không log secrets | Không làm rò rỉ secret qua log; log JSON có cấu trúc giúp các công cụ giám sát (Loki, Datadog...) tự động parse và lọc lỗi dễ dàng |
| Health check | Không có | Có `GET /health` (liveness) và `GET /ready` (readiness) | Cloud dựa vào `/health` để tự restart container nếu app treo; Load Balancer dựa vào `/ready` (trả `503` nếu chưa sẵn sàng) để không đẩy traffic vào |
| Graceful shutdown | Tắt đột ngột | Dùng FastAPI `lifespan` (`is_ready = False`, chờ request xong) + bắt tín hiệu `SIGTERM` | Khi deploy bản mới hoặc dừng container, request đang chạy vẫn hoàn thành trả `200` thay vì bị ngắt giữa chừng |

---

## Part 2: Docker Containerization (CP2)

### Exercise 2.1: Trả lời 4 câu hỏi về Dockerfile (`02-docker/develop/Dockerfile`)
1. **Base image là gì?** `python:3.11` (bản Python đầy đủ, dung lượng lớn ~1 GB).
2. **Working directory là gì?** `/app` (`WORKDIR /app`).
3. **Tại sao `COPY requirements.txt` đứng trước `COPY . .` (hay `COPY app.py`)?** Để tận dụng cơ chế **Docker layer cache**. Thư viện (`requirements.txt`) ít thay đổi hơn code (`app.py`), nên khi sửa code và build lại, Docker giữ nguyên cache của các layer trên (không phải chạy lại `pip install`), giúp build nhanh hơn rất nhiều.
4. **`CMD` vs `ENTRYPOINT` khác nhau thế nào?** `CMD` là lệnh mặc định khi container khởi động và **bị ghi đè** hoàn toàn nếu truyền lệnh khác lúc `docker run`; còn `ENTRYPOINT` cố định chương trình thực thi chính (tham số truyền thêm lúc `docker run` sẽ được nối vào sau `ENTRYPOINT` chứ không ghi đè).

### Exercise 2.2: Kết quả gọi container
```bash
curl -i -X POST "http://localhost:8000/ask?question=What+is+Docker?"
```
```text
HTTP/1.1 200 OK
date: Thu, 26 Nov 2026 08:17:14 GMT
server: uvicorn
content-length: 103
content-type: application/json

{"answer":"Container là cách đóng gói app để chạy ở mọi nơi. Build once, run anywhere!"}%  
```

### Exercise 2.3: So sánh kích thước image (`docker images`)
*(Số liệu tự đo bằng `docker images | grep my-agent`)*
- **Develop (`my-agent:develop`):** `1.67 GB` (`1670 MB` Disk Usage / `415 MB` Content Size)
- **Production (`my-agent:advanced`):** `265 MB` Disk Usage / `57.5 MB` Content Size
- **Chênh lệch:** Giảm **84.1%** (theo Disk Usage: `(1670 - 265) / 1670`) / **86.1%** (theo Content Size: `(415 - 57.5) / 415`).
  - **Lý do giảm dung lượng:** Stage `runtime` dùng base image `python:3.11-slim` nhẹ hơn nhiều so với `python:3.11` đầy đủ, và chỉ copy các gói đã cài từ `/root/.local` của stage `builder` sang, bỏ lại toàn bộ công cụ biên dịch (`gcc`, `libpq-dev`) và file rác build ở stage 1.

### Exercise 2.4: Stack Docker Compose + Nginx
- **Sơ đồ các service trong stack (mạng nội bộ `internal`):**
```text
Client (curl) ──▶ Nginx (:80, :443) ──▶ Agent (:8000, internal) ──▶ Redis (:6379)
                                                   │
                                                   └───────────────▶ Qdrant (:6333)
```
  - `nginx`: Reverse proxy / Load balancer, là service duy nhất expose port `80`/`443` ra ngoài.
  - `agent`: Chạy FastAPI (2 workers), phụ thuộc `redis` và `qdrant` ở trạng thái `healthy`.
  - `redis`: Cache cho session và rate limiting.
  - `qdrant`: Vector database cho RAG.
- **Kết quả test qua Nginx:**
```text
$ curl -i http://localhost/health
HTTP/1.1 200 OK
Server: nginx
Date: Thu, 26 Nov 2026 08:30:00 GMT
Content-Type: application/json
Content-Length: 96
Connection: keep-alive
X-Frame-Options: DENY
X-Content-Type-Options: nosniff
X-XSS-Protection: 1; mode=block

{"status":"ok","uptime_seconds":20.9,"version":"2.0.0","timestamp":"2026-11-26T08:30:00.638661"}

$ curl -i -X POST http://localhost/ask -H "Content-Type: application/json" -d '{"question": "Explain microservices"}'
HTTP/1.1 200 OK
Server: nginx
Date: Thu, 26 Nov 2026 08:30:11 GMT
Content-Type: application/json
Content-Length: 126
Connection: keep-alive
X-Frame-Options: DENY
X-Content-Type-Options: nosniff
X-XSS-Protection: 1; mode=block

{"answer":"Đây là câu trả lời từ AI agent (mock). Trong production, đây sẽ là response từ OpenAI/Anthropic."}
```

---

## Part 3: Cloud Deployment (CP6 — Deploy Agent Part 6)

### Exercise 3.1 / 3.2: Thông tin Deploy lên Render
- **Nền tảng chọn:** Render (Web Service — Docker runtime, Root Directory: `06-lab-complete`)
- **Public URL:** `https://k5-l3b-day14-vuxuanbach-2a202603803-3ydt.onrender.com`
- **Screenshots:**
  - `screenshots/dashboard.png`
  - `screenshots/running.png`
  - `screenshots/test.png`

**Kết quả 4 lệnh tự kiểm trên URL public (`BASE=https://k5-l3b-day14-vuxuanbach-2a202603803-3ydt.onrender.com`):**
```text
$ curl -sS -o /dev/null -w '%{http_code}\n' "$BASE/health"
200
$ curl -sS -o /dev/null -w '%{http_code}\n' "$BASE/ready"
200
$ curl -sS -o /dev/null -w '%{http_code}\n' -X POST "$BASE/ask" -H 'Content-Type: application/json' -d '{"question":"Hello"}'
401
$ curl -sS -o /dev/null -w '%{http_code}\n' -X POST "$BASE/ask" -H 'Content-Type: application/json' -H "X-API-Key: $AGENT_API_KEY" -d '{"question":"Hello"}'
200
```

### So sánh `railway.toml` và `render.yaml`
- **Định dạng & Mục tiêu:** `railway.toml` dùng định dạng **TOML** tối giản, chỉ cấu hình build (`[build] builder = "DOCKERFILE"`) và healthcheck (`[deploy] healthcheckPath = "/health"`). Trong khi đó `render.yaml` dùng định dạng **YAML** theo mô hình **Blueprint (Infrastructure as Code)**, mô tả trọn vẹn cả service (`type: web`, `runtime: docker`, `name`, `healthCheckPath`) trong một file.
- **Quản lý biến môi trường & Secret:** Với Railway, biến môi trường và Redis được tạo và liên kết trực tiếp trên Dashboard/CLI (`railway variables set`, `${{Redis.REDIS_URL}}`). Với Render, `render.yaml` cho phép khai báo sẵn danh sách `envVars` ngay trong file config và hỗ trợ `generateValue: true` (tự sinh secret ngẫu nhiên) hoặc `sync: false` (nhắc người dùng tự nhập secret trên Dashboard để không bao giờ lưu secret vào Git).

### Exercise 3.3: Pipeline CI/CD trên Google Cloud Run
Đọc `03-cloud-deployment/production-cloud-run/cloudbuild.yaml` và `service.yaml`, pipeline CI/CD tự động chạy khi push lên nhánh `main` qua 4 bước tuần tự:
1. **`test`:** Chạy unit test bằng `pytest` bên trong container `python:3.11-slim`.
2. **`build`:** Build Docker image gắn tag `$COMMIT_SHA` và `latest` (tận dụng `--cache-from` để tăng tốc).
3. **`push`:** Đẩy Docker image vừa build lên Google Container Registry (`gcr.io/$PROJECT_ID/ai-agent`).
4. **`deploy`:** Triển khai lên Cloud Run (`asia-southeast1`, `min-instances=1`, `max-instances=10`, RAM `512Mi`, CPU `1`), inject secret từ Google Secret Manager, và dùng `service.yaml` để cấu hình `livenessProbe` (`/health`) cùng `startupProbe` (`/ready`).

---

## Part 4: API Security (CP3)

### Exercise 4.1 – 4.3: Kết quả test `curl -i` (401 / 200 / 429)
*(Lưu ý: CHE TOKEN trước khi dán!)*

1. **Trường hợp thiếu/sai key (`401 Unauthorized`):**
```http
HTTP/1.1 401 Unauthorized
date: Thu, 26 Nov 2026 08:35:07 GMT
server: uvicorn
content-length: 67
content-type: application/json

{"detail":"Missing API key. Include header: X-API-Key: <your-key>"}
```

2. **Trường hợp hợp lệ (`200 OK`):**
```http
HTTP/1.1 200 OK
date: Thu, 26 Nov 2026 08:35:21 GMT
server: uvicorn
content-length: 114
content-type: application/json

{"question":"Hello","answer":"Agent đang hoạt động tốt! (mock response) Hỏi thêm câu hỏi đi nhé."}
```

3. **Trường hợp vượt giới hạn tốc độ (`429 Too Many Requests`):**
```http
# Vòng lặp 15 requests với tài khoản student (giới hạn 10 req/phút):
# Request 1..9: HTTP/1.1 200 OK
# Request 10..15: HTTP/1.1 429 Too Many Requests

HTTP/1.1 429 Too Many Requests
date: Thu, 26 Nov 2026 08:38:23 GMT
server: uvicorn
x-ratelimit-limit: 10
x-ratelimit-remaining: 0
x-ratelimit-reset: 1795682364
retry-after: 11
content-length: 98
content-type: application/json
x-content-type-options: nosniff
x-frame-options: DENY
x-xss-protection: 1; mode=block
referrer-policy: strict-origin-when-cross-origin

{"detail":{"error":"Rate limit exceeded","limit":10,"window_seconds":60,"retry_after_seconds":11}}
```

### Exercise 4.4: Giải thích Cost Guard
- **Cách triển khai Cost Guard:**
  - Quy đổi số lượng `input_tokens` và `output_tokens` của mỗi request thành chi phí USD dựa theo bảng giá model (`PRICE_PER_1K_INPUT_TOKENS`, `PRICE_PER_1K_OUTPUT_TOKENS`), cộng dồn vào bộ đếm chi tiêu theo ngày/tháng cho từng user (và tổng toàn hệ thống).
  - Trong `check_budget()` trước khi gọi LLM: nếu user vượt ngân sách (`daily_budget_usd` / `monthly_budget_usd`) thì chặn và trả về **`402 Payment Required`** (vượt ngân sách tổng hệ thống trả `503`); đồng thời cảnh báo khi chi tiêu chạm ngưỡng (ví dụ 80%).
- **Phân biệt Rate Limit vs Cost Guard (vì sao cần cả hai):**
  - **Rate Limit (`429`)** bảo vệ **tốc độ và hạ tầng** (ngăn user spam quá nhiều request trong thời gian ngắn, ví dụ 10 req/phút).
  - **Cost Guard (`402`)** bảo vệ **tiền / ngân sách** (một user có thể gọi từ tốn dưới ngưỡng rate limit nhưng gửi prompt cực dài tốn rất nhiều token, hoặc gọi đều đặn cả ngày/tháng vượt ngân sách — lúc này chỉ có Cost Guard mới chặn được). Vì vậy production cần cả hai lớp bảo vệ.

---

## Part 5: Scaling & Reliability (CP4)

### Exercise 5.1 – 5.5: Ghi chú & Kết quả test
- **Phân biệt Liveness (`/health`) vs Readiness (`/ready`):**
  - `GET /health` (**Liveness probe**): Kiểm tra xem process của agent còn sống hay không. Nếu fail (non-200), platform/Docker sẽ restart container.
  - `GET /ready` (**Readiness probe**): Kiểm tra agent đã sẵn sàng nhận traffic chưa (đã khởi tạo xong, kết nối được Redis, và chưa nhận tín hiệu shutdown). Nếu chưa sẵn sàng, trả `503` để Load Balancer tạm ngừng đẩy request vào instance đó.
- **Vì sao state lưu trong RAM bị hỏng khi scale nhiều instance:**
  - Khi chạy nhiều instance sau Load Balancer (Nginx), các request trong cùng một phiên hội thoại có thể bị điều hướng tới các instance khác nhau. Nếu lịch sử chat hoặc rate limit lưu cục bộ trong RAM của từng instance, instance sau sẽ không thấy dữ liệu của instance trước (mất ngữ cảnh hội thoại). Vì vậy cần lưu state tập trung vào **Redis** để mọi instance đều stateless.
- **Kết quả chạy `python test_stateless.py` với `--scale agent=3`:**
  - Nginx chia đều 5 request qua 3 instance khác nhau (`instance-8a9c58`, `instance-85e29c`, `instance-80c954`), nhưng khi đọc lại `/chat/{session_id}/history` vẫn giữ nguyên đủ **10 messages** (5 câu hỏi + 5 câu trả lời) nhờ lưu chung trong Redis.
```text
============================================================
Stateless Scaling Demo
============================================================

Session ID: e8e79fd6-fc2d-4e6e-8696-15e4707b36de

Request 1: [instance-8a9c58]
  Q: What is Docker?
  A: Container là cách đóng gói app để chạy ở mọi nơi. Build once, run anywhere!...

Request 2: [instance-85e29c]
  Q: Why do we need containers?
  A: Tôi là AI agent được deploy lên cloud. Câu hỏi của bạn đã được nhận....

Request 3: [instance-80c954]
  Q: What is Kubernetes?
  A: Tôi là AI agent được deploy lên cloud. Câu hỏi của bạn đã được nhận....

Request 4: [instance-8a9c58]
  Q: How does load balancing work?
  A: Tôi là AI agent được deploy lên cloud. Câu hỏi của bạn đã được nhận....

Request 5: [instance-85e29c]
  Q: What is Redis used for?
  A: Đây là câu trả lời từ AI agent (mock). Trong production, đây sẽ là response từ O...

------------------------------------------------------------
Total requests: 5
Instances used: {'instance-8a9c58', 'instance-80c954', 'instance-85e29c'}
✅ All requests served despite different instances!

--- Conversation History ---
Total messages: 10
  [user]: What is Docker?...
  [assistant]: Container là cách đóng gói app để chạy ở mọi nơi. Build once...
  [user]: Why do we need containers?...
  [assistant]: Tôi là AI agent được deploy lên cloud. Câu hỏi của bạn đã đư...
  [user]: What is Kubernetes?...
  [assistant]: Tôi là AI agent được deploy lên cloud. Câu hỏi của bạn đã đư...
  [user]: How does load balancing work?...
  [assistant]: Tôi là AI agent được deploy lên cloud. Câu hỏi của bạn đã đư...
  [user]: What is Redis used for?...
  [assistant]: Đây là câu trả lời từ AI agent (mock). Trong production, đây...

✅ Session history preserved across all instances via Redis!
```

---

## Part 6: Final Project (`06-lab-complete/` — CP5)

### Kết quả chấm tự động (`python check_production_ready.py`)
*(Dán phần "📋 Checklist Deliverable" của output đạt `PASS 12/12` vào đây)*
```text
================================================================
  📋 Checklist Deliverable
     ✅ Dockerfile (multi-stage, < 500 MB)
     ✅ docker-compose.yml (agent + redis)
     ✅ .dockerignore
     ✅ Health check endpoint (GET /health)
     ✅ Readiness endpoint (GET /ready)
     ✅ API Key authentication
     ✅ Rate limiting
     ✅ Cost guard
     ✅ Config từ environment variables
     ✅ Structured logging
     ✅ Graceful shutdown
     ✅ Public URL ready (Railway / Render config)
----------------------------------------------------------------
  Result: 12/12 tiêu chí đạt · 43/43 checks passed
  🎉 PASS 12/12 — PRODUCTION READY! Deploy nào!
================================================================
```

---

## Ghi chú Part 7 (CP7 & CP8)
*(Phần Benchmark & Observability được báo cáo chi tiết trong `BENCHMARK_REPORT.md`, kèm file trong `reports/`, `benchmark-results/` và 4 ảnh trong `screenshots/`)*
- [x] `BENCHMARK_REPORT.md`
- [x] `reports/load_v2_c1.json` ... `load_v2_c100.json`, `load_v2_slow_*.json`, `eval_v1.json`, `eval_v2.json`, `eval_v2_fixed.json`
- [x] `benchmark-results/scale_1_stats.csv`, `scale_3_stats.csv`
- [x] `screenshots/grafana-dashboard.png`, `jaeger-slow-trace.png`, `jaeger-error-trace.png`, `prometheus-alert-firing.png`

---

## AI Log (Bắt buộc nếu có dùng AI theo `RULES.md`)
| Thời điểm / Phần | Đã hỏi AI nội dung gì | AI trả lời / gợi ý gì | Tự sửa & tự kiểm tra lại thế nào |
|------------------|------------------------|------------------------|----------------------------------|
| Part 1–5 (CP1–CP4) | Giải thích khái niệm 12-Factor, Docker layer cache, API Security (401/429/402), Stateless Redis | Giải thích cơ chế, lưu ý khác biệt của lớp K5 (query param, `/auth/token`, `-p` cho Compose) | Tự chạy từng ví dụ, đo `docker images`, test `curl -i`, chạy `test_stateless.py` với `--scale agent=3` |
| Part 6 (CP5) | Hướng dẫn hoàn thiện các `TODO` trong `06-lab-complete/` | Gợi ý triển khai `config.py`, `auth.py`, `redis_client.py`, `rate_limiter.py`, `cost_guard.py`, `Dockerfile` multi-stage, `docker-compose.yml`, `railway.toml`/`render.yaml` | Tự chạy `python check_production_ready.py` (có Docker) xác nhận đạt **`PASS 12/12` (43/43 checks passed)** |
| Part 3 & Part 7 (CP6–CP8) | Hướng dẫn deploy Render, sửa lỗi `Dockerfile` ở `benchmark-observability/production`, giải thích số liệu & trace | Phát hiện thiếu `PYTHONUSERBASE`/`PYTHONPATH` trong `Dockerfile` mẫu, hướng dẫn `KNOWLEDGE_BASE` cho 2 câu eval sai | Tự deploy lên Render (`200/200/401/200`), chạy `eval_v2_fixed.json` đạt `23/23`, chạy Locust headless, chụp Grafana/Jaeger/Prometheus |
