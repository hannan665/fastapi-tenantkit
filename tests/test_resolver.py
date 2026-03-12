"""Tests for TenantResolver."""

import pytest
from unittest.mock import MagicMock

from fastapi_tenantkit.tenancy.resolver import TenantResolver


def _make_request(headers: dict):
    req = MagicMock()
    req.headers = headers
    return req


def test_resolves_x_tenant_header():
    resolver = TenantResolver()
    req = _make_request({"X-Tenant": "acme", "host": "example.com"})
    name, method = resolver.resolve(req)
    assert name == "acme"
    assert method == "x-tenant"


def test_header_lowercased():
    resolver = TenantResolver()
    req = _make_request({"X-Tenant": "ACME"})
    name, _ = resolver.resolve(req)
    assert name == "acme"


def test_no_x_tenant_returns_none():
    """Simple resolver does not fall back to host — that requires AsyncTenantResolver."""
    resolver = TenantResolver()
    req = _make_request({"host": "acme.myapp.com"})
    name, method = resolver.resolve(req)
    assert name is None
    assert method is None


def test_no_header_no_host_returns_none():
    resolver = TenantResolver()
    req = _make_request({})
    name, method = resolver.resolve(req)
    assert name is None
    assert method is None


def test_x_tenant_header_strips_whitespace():
    resolver = TenantResolver()
    req = _make_request({"X-Tenant": "  acme  "})
    name, _ = resolver.resolve(req)
    assert name == "acme"


def test_host_only_returns_none_without_x_tenant():
    """Without X-Tenant header, simple resolver returns None regardless of host."""
    resolver = TenantResolver()
    req = _make_request({"host": "acme.myapp.com:8080"})
    name, method = resolver.resolve(req)
    assert name is None
    assert method is None
