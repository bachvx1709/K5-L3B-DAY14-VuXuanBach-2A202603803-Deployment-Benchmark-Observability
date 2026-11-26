"""
Cost guard (tiêu chí 8) — Theo dõi chi phí LLM trong Redis.
"""
import logging
from datetime import datetime, timezone

from fastapi import HTTPException
import redis

from app.config import settings
from app.redis_client import r

logger = logging.getLogger("agent")

# Giá USD / 1K tokens (tham khảo gpt-4o-mini)
PRICE_INPUT_PER_1K = 0.00015
PRICE_OUTPUT_PER_1K = 0.0006


def _daily_key() -> str:
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    return f"cost:daily:{day}"


def check_budget() -> None:
    """Gọi TRƯỚC khi gọi LLM. Hết budget → raise HTTPException(status_code=402)."""
    if r is None:
        return
    try:
        current = float(r.get(_daily_key()) or 0.0)
        if current >= settings.daily_budget_usd:
            raise HTTPException(status_code=402, detail="Daily budget exceeded")
    except redis.RedisError as exc:
        logger.warning(f"Redis unavailable in cost_guard.check_budget: {exc}")


def record_cost(input_tokens: int, output_tokens: int) -> float:
    """Gọi SAU khi gọi LLM. Cộng chi phí của request vào tổng, trả về chi phí request."""
    cost = (input_tokens / 1000.0) * PRICE_INPUT_PER_1K + (output_tokens / 1000.0) * PRICE_OUTPUT_PER_1K
    if r is None:
        return cost
    try:
        key = _daily_key()
        r.incrbyfloat(key, cost)
        r.expire(key, 48 * 3600)
    except redis.RedisError as exc:
        logger.warning(f"Redis unavailable in cost_guard.record_cost: {exc}")
    return cost
