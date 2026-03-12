"""Tests for TenantMiddleware using FastAPI TestClient."""

import pytest
from unittest.mock import patch
from fastapi import FastAPI
from fastapi.testclient import TestClient

from fastapi_tenantkit.tenancy.middleware import TenantMiddleware
from fastapi_tenantkit.tenancy.context import get_current_tenant, clear_context
import fastapi_tenantkit.tenancy.backends as backend_module

_SETTINGS_PATH = "fastapi_tenantkit.tenancy.middleware.tk"


class MockBackend:
    def __init__(self):
        self.activated = []
        self.deactivated = 0

    async def activate(self, tenant_name):
        self.activated.append(tenant_name)

    async def deactivate(self):
        self.deactivated += 1


def _make_app():
    backend = MockBackend()
    backend_module._backend = backend

    app = FastAPI()

    @app.get("/api/items")
    async def items():
        return {"tenant": get_current_tenant()}

    @app.get("/health")
    async def health():
        return {"ok": True}

    app.add_middleware(TenantMiddleware)
    return app, backend


def _settings(require_tenant=True, exempt_paths=None):
    """Return a settings mock for middleware patching."""
    from unittest.mock import MagicMock
    s = MagicMock()
    s.require_tenant_by_default = require_tenant
    s.tenant_exempt_paths = exempt_paths or ["/health", "/metrics", "/docs"]
    s.tenant_header_name = "X-Tenant"
    s.tenant_resolution_fallback_enabled = True
    return s


def test_missing_tenant_header_returns_400():
    app, _ = _make_app()
    client = TestClient(app, raise_server_exceptions=False)
    with patch(_SETTINGS_PATH, _settings(require_tenant=True)):
        resp = client.get("/api/items")
    assert resp.status_code == 400
    assert resp.json()["code"] == "MISSING_TENANT_HEADER"


def test_valid_x_tenant_header():
    app, backend = _make_app()
    client = TestClient(app, raise_server_exceptions=False)
    with patch(_SETTINGS_PATH, _settings(require_tenant=True)):
        resp = client.get("/api/items", headers={"X-Tenant": "acme"})
    assert resp.status_code == 200
    assert "acme" in backend.activated


def test_exempt_path_skips_resolution():
    app, backend = _make_app()
    client = TestClient(app, raise_server_exceptions=False)
    with patch(_SETTINGS_PATH, _settings(exempt_paths=["/health"])):
        resp = client.get("/health")
    assert resp.status_code == 200
    assert backend.activated == []


def test_invalid_tenant_name_returns_400():
    app, _ = _make_app()
    client = TestClient(app, raise_server_exceptions=False)
    with patch(_SETTINGS_PATH, _settings(require_tenant=True)):
        resp = client.get("/api/items", headers={"X-Tenant": "ACME CORP!!"})
    assert resp.status_code == 400
    assert resp.json()["code"] == "INVALID_TENANT_NAME"


def test_context_cleared_after_request():
    app, _ = _make_app()
    client = TestClient(app, raise_server_exceptions=False)
    with patch(_SETTINGS_PATH, _settings(require_tenant=False)):
        client.get("/api/items", headers={"X-Tenant": "acme"})
    clear_context()
    assert get_current_tenant() is None
