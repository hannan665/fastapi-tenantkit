"""Tests for JWT validation logic (no database, no cache)."""

import time
import pytest
import jwt as pyjwt

from fastapi_tenantkit.auth.jwt import AuthUser
from fastapi_tenantkit.exceptions import AuthenticationError, UserBlockedError

SECRET = "test-secret-key"
ALGORITHM = "HS256"


def _make_token(payload: dict, secret=SECRET, algorithm=ALGORITHM) -> str:
    return pyjwt.encode(payload, secret, algorithm=algorithm)


def _make_auth_user(**kwargs) -> AuthUser:
    return AuthUser(secret_key=SECRET, algorithm=ALGORITHM, **kwargs)


@pytest.fixture
def auth():
    return _make_auth_user()


# -- validate_token -------------------------------------------------------

@pytest.mark.asyncio
async def test_valid_token(auth):
    token = _make_token({"user_id": "u1", "tenant": "acme", "exp": int(time.time()) + 3600})
    # No user_loader → returns claims-only data
    data = await auth.validate_token(token, tenant_name="acme")
    assert data["id"] == "u1"
    assert data["tenant"] == "acme"


@pytest.mark.asyncio
async def test_expired_token(auth):
    token = _make_token({"user_id": "u1", "exp": int(time.time()) - 10})
    with pytest.raises(AuthenticationError, match="expired"):
        await auth.validate_token(token, tenant_name="acme")


@pytest.mark.asyncio
async def test_invalid_signature(auth):
    token = _make_token({"user_id": "u1"}, secret="wrong-secret")
    with pytest.raises(AuthenticationError):
        await auth.validate_token(token, tenant_name="acme")


@pytest.mark.asyncio
async def test_wrong_tenant_claim(auth):
    token = _make_token({"user_id": "u1", "tenant": "other-tenant"})
    with pytest.raises(AuthenticationError, match="does not belong"):
        await auth.validate_token(token, tenant_name="acme")


@pytest.mark.asyncio
async def test_no_user_id_raises(auth):
    # Token with no user_id or sub claims at all.
    token = _make_token({"tenant": "acme"})
    with pytest.raises(AuthenticationError, match="user_id"):
        await auth.validate_token(token, tenant_name="acme")


@pytest.mark.asyncio
async def test_sub_used_as_fallback_user_id(auth):
    token = _make_token({"sub": "u42", "tenant": "acme"})
    data = await auth.validate_token(token, tenant_name="acme")
    assert data["id"] == "u42"


@pytest.mark.asyncio
async def test_no_token_raises(auth):
    with pytest.raises(AuthenticationError, match="No token"):
        await auth.validate_token("", tenant_name="acme")


@pytest.mark.asyncio
async def test_no_tenant_raises(auth):
    from fastapi_tenantkit.tenancy.context import clear_context
    clear_context()
    token = _make_token({"user_id": "u1"})
    with pytest.raises(AuthenticationError, match="No tenant context"):
        await auth.validate_token(token)


# -- user_loader ---------------------------------------------------------

@pytest.mark.asyncio
async def test_user_loader_called():
    async def loader(user_id, tenant_name):
        return {"id": user_id, "email": "a@b.com", "is_blocked": False}

    auth = _make_auth_user(user_loader=loader)
    token = _make_token({"user_id": "u1", "tenant": "acme"})
    data = await auth.validate_token(token, tenant_name="acme")
    assert data["email"] == "a@b.com"


@pytest.mark.asyncio
async def test_blocked_user_raises():
    async def loader(user_id, tenant_name):
        return {"id": user_id, "is_blocked": True}

    auth = _make_auth_user(user_loader=loader)
    token = _make_token({"user_id": "u1", "tenant": "acme"})
    with pytest.raises(UserBlockedError):
        await auth.validate_token(token, tenant_name="acme")


@pytest.mark.asyncio
async def test_user_not_found_raises():
    async def loader(user_id, tenant_name):
        return None

    auth = _make_auth_user(user_loader=loader)
    token = _make_token({"user_id": "u1", "tenant": "acme"})
    with pytest.raises(AuthenticationError, match="not found"):
        await auth.validate_token(token, tenant_name="acme")


# -- _check_tenant_claim (mirrors django-tenantkit TestTenantClaimCheck) -

def test_check_tenant_claim_matching_passes(auth):
    auth._check_tenant_claim({"tenant": "acme", "user_id": "1"}, "acme")  # no raise


def test_check_tenant_claim_mismatch_raises(auth):
    with pytest.raises(AuthenticationError, match="does not belong to this tenant"):
        auth._check_tenant_claim({"tenant": "tenant_b"}, "tenant_a")


def test_check_tenant_claim_missing_claim_passes(auth):
    """Tokens without a tenant claim are allowed (backward compatible)."""
    auth._check_tenant_claim({"user_id": "1"}, "acme")  # no raise


@pytest.mark.asyncio
async def test_cross_tenant_token_rejected():
    """Token issued for tenant_b must be rejected when active tenant is tenant_a."""
    from fastapi_tenantkit.tenancy.context import set_current_tenant, clear_context
    clear_context()
    set_current_tenant("tenant_a")
    auth = _make_auth_user()
    token = _make_token({"user_id": "u1", "tenant": "tenant_b"})
    with pytest.raises(AuthenticationError, match="does not belong to this tenant"):
        await auth.validate_token(token)
    clear_context()


@pytest.mark.asyncio
async def test_correct_tenant_token_accepted():
    """Token with matching tenant claim authenticates normally."""
    from fastapi_tenantkit.tenancy.context import set_current_tenant, clear_context
    clear_context()
    set_current_tenant("acme")
    auth = _make_auth_user()
    token = _make_token({"user_id": "u1", "tenant": "acme"})
    result = await auth.validate_token(token)
    assert result["tenant"] == "acme"
    clear_context()


# -- helpers -------------------------------------------------------------

def test_has_role():
    auth = _make_auth_user()
    assert auth.has_role({"roles": ["admin", "editor"]}, "admin")
    assert not auth.has_role({"roles": ["editor"]}, "admin")
    assert auth.has_role({"roles": ["editor"]}, ["editor", "admin"])


def test_has_permission():
    auth = _make_auth_user()
    assert auth.has_permission({"permissions": ["read", "write"]}, "read")
    assert not auth.has_permission({"permissions": ["read"]}, "delete")


def test_compute_cache_ttl_caps_to_remaining_lifetime():
    auth = _make_auth_user(cache_timeout=300)
    exp = int(time.time()) + 60   # token expires in 60 seconds
    token = _make_token({"user_id": "u1", "exp": exp})
    ttl = auth._compute_cache_ttl(token)
    assert ttl <= 60
    assert ttl > 0
