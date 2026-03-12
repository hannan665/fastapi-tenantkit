# fastapi-tenantkit

Pluggable multi-tenant toolkit for FastAPI with PostgreSQL schema and database isolation.

Sibling package to [django-tenantkit](https://github.com/hannan665/django-tenantkit) — same architecture, built for async FastAPI services.

## Features

- Two isolation modes: **schema** (PostgreSQL `search_path`) or **database** (separate DB per tenant)
- ASGI-safe tenant context via `contextvars`
- JWT authentication with async validation and TTL caching (in-process or Redis)
- FastAPI dependency injection (`CurrentUser`, `require_role`, etc.)
- Starlette middleware for automatic tenant and auth resolution
- SQLAlchemy 2.0 async session management

## Installation

```bash
pip install fastapi-tenantkit
```

Optional extras:

```bash
pip install fastapi-tenantkit[redis]    # Redis token cache
pip install fastapi-tenantkit[alembic]  # Alembic migrations
pip install fastapi-tenantkit[all]      # Everything
```

## Quick Start

```python
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import create_async_engine
from fastapi_tenantkit import init_backend, init_auth
from fastapi_tenantkit.tenancy.middleware import TenantMiddleware
from fastapi_tenantkit.auth.middleware import AuthMiddleware
from fastapi_tenantkit.auth.dependencies import CurrentUser

engine = create_async_engine("postgresql+asyncpg://user:pass@localhost/mydb")
init_backend(engine, mode="schema")   # or mode="database"
init_auth(secret_key="your-secret")

app = FastAPI()
app.add_middleware(AuthMiddleware)
app.add_middleware(TenantMiddleware)   # runs first (outermost)

@app.get("/me")
async def me(user: CurrentUser):
    return user
```

Send `X-Tenant: acme` on every request. The middleware resolves the tenant, sets the context, and clears it after the response.

## Configuration

Settings are read from environment variables prefixed with `TENANTKIT_`:

| Variable | Default | Description |
|---|---|---|
| `TENANTKIT_TENANT_DB_MODE` | `schema` | `schema` or `database` |
| `TENANTKIT_DATABASE_URL` | `""` | SQLAlchemy async DSN |
| `TENANTKIT_TENANT_HEADER_NAME` | `X-Tenant` | Tenant resolution header |
| `TENANTKIT_REQUIRE_TENANT_BY_DEFAULT` | `true` | Return 400 if tenant missing |
| `TENANTKIT_TENANT_EXEMPT_PATHS` | `["/health", "/docs", ...]` | Paths that skip tenant resolution |
| `TENANTKIT_JWT_SECRET_KEY` | `""` | JWT verification secret |
| `TENANTKIT_JWT_ALGORITHM` | `HS256` | JWT algorithm |
| `TENANTKIT_AUTH_CACHE_TIMEOUT` | `300` | Token cache TTL (seconds) |
| `TENANTKIT_REQUIRE_AUTH_BY_DEFAULT` | `true` | Return 401 if token missing |
| `TENANTKIT_AUTH_EXEMPT_PATHS` | `["/health", "/docs", ...]` | Paths that skip auth |
| `TENANTKIT_REDIS_URL` | `None` | Redis URL for distributed cache |

## Database Sessions

```python
from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi_tenantkit.tenancy.session import get_session

@app.get("/items")
async def list_items(session: AsyncSession = Depends(get_session)):
    result = await session.execute(select(Item))
    return result.scalars().all()
```

The session is automatically scoped to the current tenant (sets `search_path` in schema mode, or connects to the tenant database in database mode).

## Authentication

```python
from fastapi_tenantkit.auth.dependencies import CurrentUser, OptionalUser
from fastapi_tenantkit.auth.permissions import require_role, require_permission

# Required auth
@app.get("/profile")
async def profile(user: CurrentUser):
    return user

# Optional auth
@app.get("/feed")
async def feed(user: OptionalUser):
    return {"authenticated": user is not None}

# Role check
@app.delete("/users/{id}")
async def delete_user(user: CurrentUser, _=Depends(require_role("admin"))):
    ...

# Permission check
@app.post("/publish")
async def publish(user: CurrentUser, _=Depends(require_permission("content.publish"))):
    ...
```

### User loader

Provide an async callable to load users from your database after token validation:

```python
async def load_user(user_id: str, tenant_name: str) -> dict | None:
    async with get_db_session() as session:
        user = await session.get(User, user_id)
        if not user or not user.is_active:
            return None
        return {"id": str(user.id), "email": user.email, "roles": user.roles}

init_auth(secret_key="your-secret", user_loader=load_user)
```

## Tenant Provisioning

```python
from fastapi_tenantkit.tenancy.backends import get_backend

backend = get_backend()

# Create a new tenant schema/database
await backend.create_tenant("acme")

# Remove a tenant
await backend.destroy_tenant("acme")

# List all tenants
tenants = await backend.get_all_tenants()
```

## Tenant Modes

### Schema mode (default)
One PostgreSQL database, one schema per tenant. Uses `SET search_path` per session.

```python
engine = create_async_engine("postgresql+asyncpg://user:pass@localhost/mydb")
init_backend(engine, mode="schema")
```

### Database mode
Separate PostgreSQL database per tenant. Engines are lazily created and cached.

```python
# base_url must NOT include the database name
init_backend("postgresql+asyncpg://user:pass@localhost/", mode="database")
```

## Domain-based Resolution

For domain → tenant mapping with a database lookup, use `AsyncTenantResolver`:

```python
from fastapi_tenantkit.tenancy.resolver import AsyncTenantResolver

resolver = AsyncTenantResolver()
tenant_name, method = await resolver.resolve(request, engine)
```

The async resolver queries `domains` and `tenants` tables (configurable via `TENANTKIT_DOMAIN_TABLE_NAME` / `TENANTKIT_TENANT_TABLE_NAME`).

## Requirements

- Python 3.9+
- FastAPI 0.100+
- SQLAlchemy 2.0+
- asyncpg 0.28+
- PyJWT 2.0+
- pydantic-settings 2.0+
