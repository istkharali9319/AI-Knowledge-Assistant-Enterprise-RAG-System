"""
Async Redis connection pool.

Design decisions:
- Single connection pool shared across the process (not one per request).
  redis-py manages the pool thread/coroutine-safely.
- decode_responses=True means all keys/values are str, not bytes;
  callers never need to call .decode() everywhere.
- Separate helper functions for common patterns (get/set with TTL, delete,
  exists) so business logic doesn't interact with the raw client directly.
- check_redis_connection() is called by the readiness probe.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator
from typing import Any

import redis.asyncio as aioredis

from core.config import get_settings
from core.logging import get_logger

logger = get_logger(__name__)
settings = get_settings()

_redis_pool: aioredis.Redis | None = None


def create_redis_pool() -> aioredis.Redis:
    """Create and return the module-level Redis connection pool."""
    global _redis_pool
    _redis_pool = aioredis.from_url(
        settings.redis.url,
        max_connections=settings.redis.max_connections,
        decode_responses=settings.redis.decode_responses,
    )
    logger.info("redis_pool_created", url=settings.redis.url)
    return _redis_pool


async def close_redis_pool() -> None:
    """Gracefully close the Redis connection pool on shutdown."""
    global _redis_pool
    if _redis_pool:
        await _redis_pool.aclose()
        _redis_pool = None
        logger.info("redis_pool_closed")


def get_redis_pool() -> aioredis.Redis:
    """Return the active Redis pool. Raises if pool was not initialised."""
    if _redis_pool is None:
        raise RuntimeError("Redis pool not initialised. Call create_redis_pool() first.")
    return _redis_pool


async def get_redis() -> AsyncGenerator[aioredis.Redis, None]:
    """
    FastAPI dependency that yields the shared Redis client.

    Usage:
        @router.get("/example")
        async def handler(redis: aioredis.Redis = Depends(get_redis)):
            ...
    """
    yield get_redis_pool()


# ── Helper wrappers ───────────────────────────────────────────────────────────

async def cache_set(key: str, value: Any, ttl_seconds: int = 300) -> None:
    """Store a value with an expiry. Value must be JSON-serialisable or a str."""
    import json
    redis = get_redis_pool()
    serialised = value if isinstance(value, str) else json.dumps(value)
    await redis.setex(key, ttl_seconds, serialised)


async def cache_get(key: str) -> Any | None:
    """Retrieve a cached value; returns None on miss."""
    import json
    redis = get_redis_pool()
    raw = await redis.get(key)
    if raw is None:
        return None
    try:
        return json.loads(raw)
    except (TypeError, ValueError):
        return raw


async def cache_delete(key: str) -> None:
    """Remove a key from the cache."""
    redis = get_redis_pool()
    await redis.delete(key)


async def cache_exists(key: str) -> bool:
    """Return True if the key exists in Redis."""
    redis = get_redis_pool()
    return bool(await redis.exists(key))


async def check_redis_connection() -> bool:
    """Probe Redis connectivity; used by the readiness health-check endpoint."""
    try:
        redis = get_redis_pool()
        await redis.ping()
        return True
    except Exception as exc:
        logger.error("redis_connection_failed", error=str(exc))
        return False
