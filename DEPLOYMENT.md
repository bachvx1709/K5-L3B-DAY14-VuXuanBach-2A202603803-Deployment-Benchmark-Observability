# Deployment Information

## Public URL
https://k5-l3b-day14-vuxuanbach-2a202603803-3ydt.onrender.com

## Platform
Render (Web Service — Docker runtime, Root Directory: `06-lab-complete`)

## Test Commands

### Health Check & Readiness
```bash
curl -sS -o /dev/null -w '%{http_code}\n' "https://k5-l3b-day14-vuxuanbach-2a202603803-3ydt.onrender.com/health"
# Expected: 200

curl -sS -o /dev/null -w '%{http_code}\n' "https://k5-l3b-day14-vuxuanbach-2a202603803-3ydt.onrender.com/ready"
# Expected: 200
```

### API Test (Authentication & Inference)
```bash
# Không có API key -> 401
curl -sS -o /dev/null -w '%{http_code}\n' -X POST \
  "https://k5-l3b-day14-vuxuanbach-2a202603803-3ydt.onrender.com/ask" \
  -H "Content-Type: application/json" \
  -d '{"question": "Hello"}'
# Expected: 401

# Có API key -> 200
curl -X POST "https://k5-l3b-day14-vuxuanbach-2a202603803-3ydt.onrender.com/ask" \
  -H "X-API-Key: YOUR_AGENT_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"user_id": "test", "question": "Hello"}'
# Expected: 200
```

## Environment Variables Set (trên Render Dashboard — không lưu secret trong repo)
- `ENVIRONMENT` (`production`)
- `REDIS_URL` (kết nối tới Redis instance trên cloud)
- `AGENT_API_KEY` (secret cấu hình trên Render Dashboard)
- `RATE_LIMIT_PER_MINUTE`
- `DAILY_BUDGET_USD`

## Screenshots
- [Deployment dashboard](screenshots/dashboard.png)
- [Service running](screenshots/running.png)
- [Test results](screenshots/test.png)
