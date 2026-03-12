"""Tests for custom exception classes."""

import pytest
from fastapi_tenantkit.exceptions import (
    AuthenticationError,
    AuthorizationError,
    AuthServiceError,
    UserBlockedError,
    TenantRequiredError,
    TenantNotFoundError,
    TenantSwitchError,
)


def test_exception_hierarchy():
    assert issubclass(AuthenticationError, Exception)
    assert issubclass(AuthorizationError, Exception)
    assert issubclass(AuthServiceError, Exception)
    assert issubclass(UserBlockedError, Exception)
    assert issubclass(TenantRequiredError, Exception)
    assert issubclass(TenantNotFoundError, Exception)
    assert issubclass(TenantSwitchError, Exception)


def test_raise_authentication_error():
    with pytest.raises(AuthenticationError, match="bad token"):
        raise AuthenticationError("bad token")


def test_raise_tenant_required():
    with pytest.raises(TenantRequiredError):
        raise TenantRequiredError("no tenant")


def test_raise_user_blocked():
    with pytest.raises(UserBlockedError):
        raise UserBlockedError("blocked")
