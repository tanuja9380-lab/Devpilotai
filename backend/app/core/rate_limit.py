from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

import redis
from fastapi import Request

from app.core.config import get_settings
from app.core.errors import RateLimitError


class SlidingWindowRateLimiter:
    """Redis-backed rate limiter with thread-safe in-memory fallback."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._memory_buckets: dict[str, deque[float]] = defaultdict(deque)
        self._redis_client: redis.Redis | None = None
        self._redis_checked = False

    def _get_redis(self) -> redis.Redis | None:
        if self._redis_checked:
            return self._redis_client
        self._redis_checked = True
        settings = get_settings()
        try:
            client = redis.Redis.from_url(
                settings.redis_url,
                socket_connect_timeout=0.5,
                socket_timeout=0.5,
            )
            client.ping()
            self._redis_client = client
        except Exception:
            self._redis_client = None
        return self._redis_client

    def check(self, key: str, limit: int, window_seconds: int = 60) -> None:
        now = time.time()
        redis_client = self._get_redis()
        if redis_client is not None:
            try:
                pipe = redis_client.pipeline()
                bucket_key = f"rl:{key}"
                pipe.zremrangebyscore(bucket_key, 0, now - window_seconds)
                pipe.zadd(bucket_key, {f"{now}:{id(pipe)}": now})
                pipe.zcard(bucket_key)
                pipe.expire(bucket_key, window_seconds + 5)
                _, _, count, _ = pipe.execute()
                if int(count) > limit:
                    raise RateLimitError(retry_after=window_seconds)
                return
            except RateLimitError:
                raise
            except Exception:
                # Fall back to local memory if Redis becomes transiently unavailable
                pass

        with self._lock:
            bucket = self._memory_buckets[key]
            cutoff = now - window_seconds
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if len(bucket) >= limit:
                raise RateLimitError(retry_after=window_seconds)
            bucket.append(now)


rate_limiter = SlidingWindowRateLimiter()


def rate_limit_dependency(scope: str, limit: int | None = None, window_seconds: int = 60):
    async def _dependency(request: Request) -> None:
        settings = get_settings()
        if settings.environment == "test" and request.headers.get("X-Test-RateLimit") != "1":
            return
        max_requests = limit or settings.rate_limit_per_minute
        client_ip = request.client.host if request.client else "unknown"
        rate_limiter.check(f"{scope}:{client_ip}", max_requests, window_seconds)

    return _dependency
