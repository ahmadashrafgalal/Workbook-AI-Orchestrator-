"""Fixed-window rate limiter.

Uses Redis when configured so limits are shared by every API replica; falls back
to an in-process store for single-instance and test setups.
"""

import asyncio
import logging
import time
from typing import Protocol

from workbook.core.errors import RateLimited

log = logging.getLogger(__name__)


class RateLimiter(Protocol):
    async def hit(self, key: str, limit: int, window_seconds: int) -> None:
        """Count one request; raise RateLimited when the limit is exceeded."""

    async def reset(self, key: str) -> None: ...

    async def ping(self) -> bool: ...


class MemoryRateLimiter:
    def __init__(self) -> None:
        self._buckets: dict[str, tuple[int, float]] = {}
        self._lock = asyncio.Lock()

    async def hit(self, key: str, limit: int, window_seconds: int) -> None:
        now = time.monotonic()
        async with self._lock:
            count, expires = self._buckets.get(key, (0, now + window_seconds))
            if now >= expires:
                count, expires = 0, now + window_seconds
            count += 1
            self._buckets[key] = (count, expires)
            if len(self._buckets) > 50_000:  # bound memory
                self._buckets = {k: v for k, v in self._buckets.items() if v[1] > now}
        if count > limit:
            raise RateLimited(retry_after=max(1, int(expires - now)))

    async def reset(self, key: str) -> None:
        async with self._lock:
            self._buckets.pop(key, None)

    async def ping(self) -> bool:
        return True


class RedisRateLimiter:
    def __init__(self, url: str) -> None:
        from redis.asyncio import Redis

        self._redis = Redis.from_url(url, socket_timeout=2, socket_connect_timeout=2)

    async def hit(self, key: str, limit: int, window_seconds: int) -> None:
        bucket = f"rl:{key}:{int(time.time() // window_seconds)}"
        try:
            pipe = self._redis.pipeline()
            pipe.incr(bucket)
            pipe.expire(bucket, window_seconds + 1)
            count, _ = await pipe.execute()
        except Exception:  # Redis outage must not take the API down: fail open, but log it.
            log.warning("Rate limiter unavailable; allowing request", exc_info=True)
            return
        if int(count) > limit:
            raise RateLimited(retry_after=window_seconds - int(time.time() % window_seconds))

    async def reset(self, key: str) -> None:
        try:
            keys = [k async for k in self._redis.scan_iter(f"rl:{key}:*")]
            if keys:
                await self._redis.delete(*keys)
        except Exception:
            log.warning("Rate limiter reset failed", exc_info=True)

    async def ping(self) -> bool:
        try:
            return bool(await self._redis.ping())
        except Exception:
            return False


_limiter: RateLimiter | None = None


def get_rate_limiter() -> RateLimiter:
    global _limiter
    if _limiter is None:
        from workbook.core.config import get_settings

        url = get_settings().redis_url
        _limiter = RedisRateLimiter(url) if url else MemoryRateLimiter()
    return _limiter


def set_rate_limiter(limiter: RateLimiter) -> None:
    global _limiter
    _limiter = limiter
