"""Tests for tenant context storage."""

import pytest
from fastapi_tenantkit.tenancy.context import (
    set_current_tenant, get_current_tenant,
    set_current_schema, get_current_schema,
    set_current_engine, get_current_engine,
    set_current_request, get_current_request,
    clear_context,
)


def test_set_and_get_tenant():
    set_current_tenant("acme")
    assert get_current_tenant() == "acme"
    clear_context()


def test_default_is_none():
    clear_context()
    assert get_current_tenant() is None
    assert get_current_schema() is None
    assert get_current_engine() is None
    assert get_current_request() is None


def test_clear_context():
    set_current_tenant("acme")
    set_current_schema("acme")
    clear_context()
    assert get_current_tenant() is None
    assert get_current_schema() is None


def test_schema_independent_of_tenant():
    set_current_tenant("acme")
    set_current_schema("acme_v2")
    assert get_current_tenant() == "acme"
    assert get_current_schema() == "acme_v2"
    clear_context()


def test_request_storage():
    class FakeRequest:
        pass

    req = FakeRequest()
    set_current_request(req)
    assert get_current_request() is req
    clear_context()
    assert get_current_request() is None


def test_context_isolation_across_tasks():
    """ContextVars provide per-task isolation — verify independent values."""
    import asyncio

    results = {}

    async def task(name):
        set_current_tenant(name)
        await asyncio.sleep(0)          # yield to other tasks
        results[name] = get_current_tenant()

    async def run():
        await asyncio.gather(task("alpha"), task("beta"), task("gamma"))

    asyncio.run(run())
    assert results == {"alpha": "alpha", "beta": "beta", "gamma": "gamma"}
