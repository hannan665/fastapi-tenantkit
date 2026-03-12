"""
Simple in-process TTL cache for JWT validation results.

Falls back to this when no Redis URL is configured. Thread-safe via asyncio.Lock.
If you configure ``settings.redis_url``, the JWT module will use Redis instead.
"""

import asyncio
import time
from typing import Any, Optional


class TTLCache:
    """A minimal async-safe in-memory TTL cache.

    The asyncio.Lock is created lazily on first use so that TTLCache()
    can be instantiated outside an async context (required for Python 3.9
    where asyncio.Lock() raises RuntimeError when no event loop is running).
    """

    def __init__(self):
        self._store: dict = {}
        self._lock: Optional[asyncio.Lock] = None

    def _get_lock(self) -> asyncio.Lock:
        if self._lock is None:
            self._lock = asyncio.Lock()
        return self._lock

    async def get(self, key: str) -> Optional[Any]:
        async with self._get_lock():
            entry = self._store.get(key)
            if entry is None:
                return None
            value, expires_at = entry
            if time.monotonic() > expires_at:
                del self._store[key]
                return None
            return value

    async def set(self, key: str, value: Any, ttl: int) -> None:
        if ttl <= 0:
            return
        async with self._get_lock():
            self._store[key] = (value, time.monotonic() + ttl)

    async def delete(self, key: str) -> None:
        async with self._get_lock():
            self._store.pop(key, None)


# Module-level default cache instance.
_default_cache = TTLCache()


async def cache_get(key: str) -> Optional[Any]:
    """Get a value from the configured cache."""
    from fastapi_tenantkit.conf import settings as tk

    if tk.redis_url:
        return await _redis_get(tk.redis_url, key)
    return await _default_cache.get(key)


async def cache_set(key: str, value: Any, ttl: int) -> None:
    """Set a value in the configured cache with a TTL in seconds."""
    from fastapi_tenantkit.conf import settings as tk

    if tk.redis_url:
        await _redis_set(tk.redis_url, key, value, ttl)
        return
    await _default_cache.set(key, value, ttl)


# -- Redis helpers (only imported when redis_url is set) -----------------

async def _redis_get(url: str, key: str) -> Optional[Any]:
    try:
        import redis.asyncio as aioredis
        import json as _json

        client = aioredis.from_url(url)
        raw = await client.get(key)
        await client.aclose()
        return _json.loads(raw) if raw else None
    except Exception:
        return None


async def _redis_set(url: str, key: str, value: Any, ttl: int) -> None:
    try:
        import redis.asyncio as aioredis
        import json as _json

        client = aioredis.from_url(url)
        await client.setex(key, ttl, _json.dumps(value))
        await client.aclose()
    except Exception:
        pass
