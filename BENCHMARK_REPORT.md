# Benchmark & Observability Report — Day 14

> Copy file này thành `BENCHMARK_REPORT.md` trong repo của bạn và điền đầy đủ.
> Mọi con số phải lấy từ report JSON / CSV / screenshot thật, không ước lượng.

**Họ tên:** Vũ Xuân Bách (2A202603803)  
**Ngày chạy:** 2026-11-26  
**Môi trường:** MacBook Air (macOS), Python 3.13.7, Docker Desktop  

---

## 1. SLO của agent

| SLI | SLO | Lý do chọn ngưỡng này |
|---|---|---|
| p95 latency `/ask` | < 500 ms | Đảm bảo 95% người dùng nhận được phản hồi nhanh dưới 0.5 giây |
| Error rate `/ask` | < 2.0 % | Cho phép tối đa 2% lỗi upstream tạm thời mà không ảnh hưởng trải nghiệm chung |
| Accuracy trên golden dataset | ≥ 80 % | Đảm bảo chất lượng câu trả lời khi thay đổi prompt/knowledge base, chặn regression |

---

## 2. Benchmark hiệu năng (develop, `load_test.py`)

### 2.1 Concurrency vs latency (agent v2)

| Concurrency | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Error rate | SLO |
|---|---|---|---|---|---|---|
| 1 | 4.18 | 189.5 | 223.7 | 1691.3 | 1.0% | PASS |
| 10 | 25.94 | 192.9 | 1695.9 | 1717.0 | 0.33% | FAIL |
| 50 | 87.39 | 196.4 | 1693.1 | 1714.8 | 1.33% | FAIL |
| 100 | 45.74 | 1144.7 | 3978.2 | 4608.4 | 1.33% | FAIL |

**Nhận xét:** RPS có tăng tuyến tính theo concurrency không? Vì sao?

Không tăng tuyến tính. Từ concurrency 1 → 10 → 50, RPS tăng mạnh (4.18 → 25.94 → 87.39 req/s) nhờ tận dụng xử lý đồng thời (async I/O). Nhưng khi lên concurrency 100, RPS **tụt xuống còn 45.74 req/s** và p50/p95/p99 tăng vọt (1144ms / 3978ms / 4608ms) do 1 instance uvicorn bị bão hòa (saturation), các request phải xếp hàng chờ xử lý.

### 2.2 Tail latency

| `MOCK_SLOW_RATE` | avg (ms) | p95 (ms) | p99 (ms) |
|---|---|---|---|
| 0 | 190.8 | 218.2 | 223.0 |
| 0.03 (mặc định) | 240.5 | 221.8 | 1701.0 |
| 0.1 | 345.8 | 1694.1 | 1716.6 |

**Nhận xét:** Chỉ số nào nhạy nhất với request chậm? Vì sao SLO không nên đặt theo average?

**p99** (và **p95** khi tỷ lệ chậm lên 10%) nhạy nhất với request chậm: ở `MOCK_SLOW_RATE=0.03`, `avg` chỉ tăng nhẹ từ `190.8ms` lên `240.5ms` (vẫn rất đẹp), nhưng `p99` nhảy vọt từ `223.0ms` lên **`1701.0ms`** (gấp gần 8 lần). Do đó không thể đặt SLO theo `average` vì giá trị trung bình bị đa số request nhanh che giấu, làm bỏ sót trải nghiệm tệ của nhóm người dùng gặp tail latency.

---

## 3. Benchmark chất lượng (develop, `eval/run_eval.py`)

| Chỉ số | Agent v1 | Agent v2 | Agent v2 (sau khi sửa KB) |
|---|---|---|---|
| Accuracy | 4.3% (1/23) | 91.3% (21/23) | 100.0% (23/23) |
| Avg tokens / câu | 57.0 | 109.0 | 113.7 |
| Tổng cost (USD) | $0.000402 | $0.000760 | $0.000790 |
| Cost / câu đúng (USD) | $0.00040215 | $0.00003619 | $0.00003436 |
| Quality gate | FAIL (vs v2) | PASS (≥80%, 0 reg) | PASS (100%, 0 reg) |

**Những câu v2 trả lời sai ban đầu và cách bạn sửa:**

| ID | Keyword bị thiếu | Bạn đã sửa gì |
|---|---|---|
| `security-02` | `token`, `hết hạn`, `chữ ký` | Thêm entry về JWT vs API key vào `KNOWLEDGE_BASE` trong `develop/utils/mock_llm.py` |
| `scaling-03` | `cpu`, `memory`, `custom metrics` | Thêm entry về Kubernetes HPA metrics vào `KNOWLEDGE_BASE` trong `develop/utils/mock_llm.py` |

**Nhận xét về trade-off chất lượng / chi phí / latency giữa v1 và v2:**

- **v2** tốn nhiều token hơn (~113.7 vs 57.0 tokens/câu) và chậm hơn một chút (thêm bước retrieval ~20ms), nhưng **Accuracy tăng vọt từ 4.3% lên 100%**. Nhờ đó, chỉ số **Cost / câu đúng** của v2 (`$0.00003436`) **rẻ hơn ~11.7 lần** so với v1 (`$0.00040215`).
- Trong CI/CD, có thể dùng exit code của `run_eval.py` (trả về exit code `1` khi accuracy dưới ngưỡng hoặc có regression so với `--baseline`) để tự động chặn merge PR nếu bản mới làm giảm chất lượng.

---

## 4. Observability stack (production)

### 4.1 Screenshot

- [x] Dashboard Grafana khi đang có tải (`screenshots/grafana-dashboard.png`)
- [x] Một trace chậm trong Jaeger (`screenshots/jaeger-slow-trace.png`)
- [x] Một trace lỗi trong Jaeger (`screenshots/jaeger-error-trace.png`)
- [x] Trang Alerts của Prometheus với ít nhất 2 alert đang **firing** (`screenshots/prometheus-alert-firing.png`)

### 4.2 Thí nghiệm "phá hệ thống"

| # | Thay đổi | Alert nào firing | Thời gian từ lúc đổi → firing | Panel nào phản ánh rõ nhất |
|---|---|---|---|---|
| A | `MOCK_ERROR_RATE=0.2` | `AgentHighErrorRate` | ~1 phút (trong ngưỡng `for: 1m`) | Error rate (Golden Signals) & LLM calls theo kết quả |
| B | `MOCK_SLOW_RATE=0.3` | `AgentHighLatencyP95` | ~2–3 phút (trong ngưỡng `for: 2m`) | Latency `/ask` — p50 / p95 / p99 |
| C | `LLM_MODEL=mock-llm-large` | `LLMCostBurnRateHigh` *(lý thuyết theo `alert_rules.yml`)* | Chưa chạy riêng trong lab | Cost burn rate (USD/giờ) |
| D | `docker pause` 1 instance | `AgentInstanceDown` *(lý thuyết theo `alert_rules.yml`)* | Chưa chạy riêng trong lab | Instances up (Golden Signals) |
| E | `AGENT_VERSION=v1` | Không có alert nào | — | Retrieval hit ratio & Tokens/s |

**Thí nghiệm E không làm alert nào firing. Bạn sẽ phát hiện loại sự cố này trong production bằng cách nào?**

Vì `AGENT_VERSION=v1` vẫn trả HTTP 200 nhanh và không lỗi hạ tầng, các metric hạ tầng (RPS, error rate, latency) vẫn xanh. Để phát hiện lỗi giảm chất lượng câu trả lời trong production, phải chạy **eval tự động trên golden dataset (`run_eval.py`) trong CI/CD** trước khi deploy (kết hợp quality gate chặn merge nếu có regression), và theo dõi các chỉ số đặc thù như `retrieval_hit_ratio` hoặc phản hồi người dùng.

### 4.3 Debug bằng trace

Chọn 1 trace chậm nhất bạn tìm được:

- `trace_id`: `98938de4768996dc5c3af7001b0d2d52`
- Tổng thời gian: `1764.0` ms (`1.8` s trên Jaeger)
- Span chiếm nhiều thời gian nhất: `chat mock-llm-small` (~`1736` ms, ~`98.4`% — `agent.retrieve_context` chỉ mất `27.4` ms)
- Dòng log tương ứng (grep theo `trace_id`):

```json
{"ts": "2026-11-26T10:22:54.316833+00:00", "level": "INFO", "service": "observable-agent", "instance": "6b67138f1208", "event": "http_request", "trace_id": "98938de4768996dc5c3af7001b0d2d52", "span_id": "82ca8594379e1afc", "request_id": "d0ca4f23eb76", "method": "POST", "route": "/ask", "status": 200, "ms": 1764.0}
```

---

## 5. Benchmark scaling (production, Locust headless, 100 users, 2 phút)

| Số instance | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Failures |
|---|---|---|---|---|---|
| 1 | 66.35 | 190 | 250 | 1700 | 640 / 7927 (8.07%) |
| 3 | 65.62 | 190 | 230 | 1700 | 77 / 7845 (0.98%) |

**Giải thích kết quả:** Scale có cải thiện p95 không? Nút thắt nằm ở đâu?

- **p95 giảm nhẹ** từ `250ms` xuống `230ms`, nhưng cải thiện rõ rệt nhất là **tỉ lệ lỗi (Failures) giảm hơn 8 lần** (từ `640` lỗi / `8.07%` khi chạy 1 instance xuống còn `77` lỗi / `0.98%` khi chạy 3 instances — khớp đúng mức `MOCK_ERROR_RATE=0.01`). Khi chạy 1 instance với 100 users, 1 process uvicorn không xử lý kịp khiến nhiều request bị timeout/rớt; khi chia tải ra 3 instances qua Nginx, hệ thống không còn bị quá tải.
- **RPS không tăng thêm** (~66 req/s) vì giới hạn lúc này nằm ở **kịch bản tải của Locust** (`wait_time` giữa các request của 100 user ảo + thời gian chờ mock LLM ~190ms/request), không còn bị nghẽn ở backend agent. **p99 vẫn là `1700ms`** vì đây là độ trễ cố tình của 3% request chậm (`MOCK_SLOW_RATE=0.03`, `MOCK_SLOW_MS=1500`), không phụ thuộc số lượng instance.

---

## 6. Kết luận

- 3 điều bạn học được về benchmark & observability:
  1. Không đánh giá hiệu năng qua latency trung bình (`avg`); phải theo dõi **p95/p99** (tail latency) để thấy trải nghiệm thật của người dùng và đặt SLO chính xác.
  2. **Scale ngang nhiều instance** (từ 1 lên 3) giúp giảm mạnh tỉ lệ lỗi quá tải (từ 8.07% xuống 0.98%), nhưng cần thiết kế stateless (dùng Redis) và giám sát tập trung qua Prometheus + Grafana.
  3. **3 trụ cột Observability (Metrics – Traces – Logs)** bổ trợ chặt chẽ: Grafana/Prometheus báo động khi p95/error tăng, Jaeger chỉ ra đúng span chậm (`chat mock-llm-small`), và `trace_id` giúp grep chính xác dòng log JSON tương ứng.
- Nếu đưa agent này lên production thật, bạn sẽ thêm metric / alert nào nữa?
  - Thêm metric theo dõi **tỉ lệ rate-limit (429)** và **tỉ lệ vượt ngân sách (402)** từ `06-lab-complete/`, kèm alert khi Redis down (`up{job="redis"} == 0` hoặc `/ready` trả 503) và alert khi `retrieval_hit_ratio` tụt mạnh bất thường.
