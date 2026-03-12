"""
SQLAlchemy session dependencies for FastAPI.

Usage:

    from fastapi_tenantkit.tenancy.session import get_session

    @router.get("/items")
    async def list_items(session: AsyncSession = Depends(get_session)):
        ...

The session is automatically scoped to the current tenant (schema or database).
"""

from typing import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession

from fastapi_tenantkit.conf import settings as tk
from fastapi_tenantkit.tenancy.backends import get_backend
from fastapi_tenantkit.tenancy.context import get_current_tenant


async def get_session() -> AsyncGenerator[AsyncSession, None]:
    """
    FastAPI dependency that yields a tenant-scoped AsyncSession.

    In schema mode: sets search_path to the current tenant's schema.
    In database mode: connects to the current tenant's database.

    Must be used after TenantMiddleware has resolved the tenant.
    """
    backend = get_backend()
    session = await backend.get_session()
    try:
        yield session
        await session.commit()
    except Exception:
        await session.rollback()
        raise
    finally:
        await session.close()


async def get_public_session() -> AsyncGenerator[AsyncSession, None]:
    """
    FastAPI dependency that yields a session scoped to the public/shared schema.

    Useful for shared-data endpoints that don't need tenant isolation.
    """
    from fastapi_tenantkit.tenancy.backends.schema import SchemaBackend
    from fastapi_tenantkit.tenancy.backends import get_backend

    backend = get_backend()
    if not isinstance(backend, SchemaBackend):
        raise RuntimeError("get_public_session() is only available in schema mode.")

    session = await backend.get_session(schema=tk.public_schema_name)
    try:
        yield session
        await session.commit()
    except Exception:
        await session.rollback()
        raise
    finally:
        await session.close()
