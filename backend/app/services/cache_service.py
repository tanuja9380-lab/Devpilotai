"""Redis cache helper with graceful no-op fallback when Redis is unavailable."""

import json
import logging
from typing import Any

from app.core.config import get_settings

logger = logging.getLogger(__name__)


async def cache_get_json(key: str) -> Any | None:
    settings = get_settings()
    if not settings.redis_url:
        return None
    try:
        import redis.asyncio as aioredis

        client = aioredis.from_url(settings.redis_url, socket_connect_timeout=0.3)
        raw = await client.get(key)
        await client.aclose()
        return json.loads(raw) if raw else None
    except Exception:
        return None


async def cache_set_json(key: str, value: Any, ttl_seconds: int = 300) -> None:
    settings = get_settings()
    if not settings.redis_url:
        return
    try:
        import redis.asyncio as aioredis

        client = aioredis.from_url(settings.redis_url, socket_connect_timeout=0.3)
        await client.set(key, json.dumps(value, default=str), ex=ttl_seconds)
        await client.aclose()
    except Exception:
        pass
