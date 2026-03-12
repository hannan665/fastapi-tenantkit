"""Tests for in-process TTL cache."""

import asyncio
import time
import pytest

from fastapi_tenantkit.auth.cache import TTLCache


@pytest.mark.asyncio
async def test_set_and_get():
    cache = TTLCache()
    await cache.set("key", {"hello": "world"}, ttl=60)
    result = await cache.get("key")
    assert result == {"hello": "world"}


@pytest.mark.asyncio
async def test_expired_entry_returns_none():
    cache = TTLCache()
    await cache.set("key", "value", ttl=1)
    # Manually expire by adjusting internal store.
    cache._store["key"] = ("value", time.monotonic() - 1)
    result = await cache.get("key")
    assert result is None


@pytest.mark.asyncio
async def test_missing_key_returns_none():
    cache = TTLCache()
    assert await cache.get("nonexistent") is None


@pytest.mark.asyncio
async def test_delete():
    cache = TTLCache()
    await cache.set("key", "value", ttl=60)
    await cache.delete("key")
    assert await cache.get("key") is None


@pytest.mark.asyncio
async def test_zero_ttl_not_stored():
    cache = TTLCache()
    await cache.set("key", "value", ttl=0)
    assert await cache.get("key") is None


@pytest.mark.asyncio
async def test_concurrent_access():
    cache = TTLCache()

    async def writer(i):
        await cache.set(f"key{i}", i, ttl=60)

    async def reader(i):
        return await cache.get(f"key{i}")

    await asyncio.gather(*[writer(i) for i in range(50)])
    results = await asyncio.gather(*[reader(i) for i in range(50)])
    assert results == list(range(50))
