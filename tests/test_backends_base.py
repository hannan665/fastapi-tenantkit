"""Tests for validate_tenant_name and BaseTenantBackend."""

import pytest
from fastapi_tenantkit.tenancy.backends.base import validate_tenant_name


@pytest.mark.parametrize("name", [
    "acme",
    "acme-corp",
    "acme_123",
    "a",
    "123",
    "a-b_c",
])
def test_valid_names(name):
    validate_tenant_name(name)   # Should not raise.


@pytest.mark.parametrize("name", [
    "",
    "ACME",
    "acme corp",
    "acme.corp",
    "acme/corp",
    "'; DROP TABLE tenants; --",
    "acme\n",
    " acme",
    "acme ",
    None,
])
def test_invalid_names(name):
    with pytest.raises((ValueError, TypeError)):
        validate_tenant_name(name)
