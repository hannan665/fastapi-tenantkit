"""
fastapi-tenantkit — Pluggable multi-tenant toolkit for FastAPI.

Quick start:

    from fastapi import FastAPI
    from sqlalchemy.ext.asyncio import create_async_engine
    from fastapi_tenantkit.tenancy.backends import init_backend
    from fastapi_tenantkit.tenancy.middleware import TenantMiddleware
    from fastapi_tenantkit.auth.middleware import AuthMiddleware
    from fastapi_tenantkit.auth.jwt import init_auth

    engine = create_async_engine("postgresql+asyncpg://user:pass@localhost/mydb")
    init_backend(engine, mode="schema")
    init_auth(secret_key="your-secret", user_loader=my_user_loader)

    app = FastAPI()
    app.add_middleware(AuthMiddleware)
    app.add_middleware(TenantMiddleware)
"""

__version__ = "0.1.0"

from .exceptions import (
    AuthenticationError,
    AuthorizationError,
    AuthServiceError,
    UserBlockedError,
    TenantRequiredError,
    TenantNotFoundError,
    TenantSwitchError,
)
from .tenancy import (
    get_current_tenant,
    get_current_schema,
    get_current_engine,
    get_backend,
    init_backend,
    get_session,
)
from .auth import (
    init_auth,
    get_auth_user,
    CurrentUser,
    OptionalUser,
    CurrentTenant,
    require_role,
    require_permission,
)

__all__ = [
    "__version__",
    # exceptions
    "AuthenticationError",
    "AuthorizationError",
    "AuthServiceError",
    "UserBlockedError",
    "TenantRequiredError",
    "TenantNotFoundError",
    "TenantSwitchError",
    # tenancy
    "get_current_tenant",
    "get_current_schema",
    "get_current_engine",
    "get_backend",
    "init_backend",
    "get_session",
    # auth
    "init_auth",
    "get_auth_user",
    "CurrentUser",
    "OptionalUser",
    "CurrentTenant",
    "require_role",
    "require_permission",
]
