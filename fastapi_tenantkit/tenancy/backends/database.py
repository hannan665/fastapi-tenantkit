"""
Database-per-tenant backend.

Each tenant gets its own PostgreSQL database. Engines are created on first
access and cached in a thread/async-safe registry.

Usage:
    from fastapi_tenantkit.tenancy.backends.database import DatabaseBackend

    backend = DatabaseBackend(base_url="postgresql+asyncpg://user:pass@host/")
    # base_url should NOT include the database name; it is appended per-tenant.
"""

import asyncio
import logging
from typing import Dict, List, Optional

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine, async_sessionmaker

from fastapi_tenantkit.conf import settings as tk
from fastapi_tenantkit.exceptions import TenantSwitchError
from fastapi_tenantkit.tenancy.backends.base import BaseTenantBackend, validate_tenant_name
from fastapi_tenantkit.tenancy.context import (
    set_current_tenant,
    set_current_engine,
    get_current_engine,
    clear_context,
)

logger = logging.getLogger(__name__)


class DatabaseBackend(BaseTenantBackend):
    """
    PostgreSQL database-per-tenant isolation.

    One async engine per tenant, lazily created and cached. The
    ``base_url`` should be a DSN *without* the database name, e.g.:
        postgresql+asyncpg://user:password@localhost/

    The tenant database name is: ``{prefix}{tenant_name}``
    """

    def __init__(self, base_url: str, engine_kwargs: Optional[dict] = None):
        if not base_url.endswith("/"):
            base_url = base_url + "/"
        self._base_url = base_url
        self._engine_kwargs = engine_kwargs or {}
        self._engines: Dict[str, AsyncEngine] = {}
        self._lock = asyncio.Lock()

    # -- lifecycle -------------------------------------------------------

    async def activate(self, tenant_name: str) -> None:
        validate_tenant_name(tenant_name)
        engine = await self._get_or_create_engine(tenant_name)
        set_current_tenant(tenant_name)
        set_current_engine(engine)

    async def deactivate(self) -> None:
        clear_context()

    # -- provisioning ----------------------------------------------------

    async def create_tenant(self, tenant_name: str) -> dict:
        validate_tenant_name(tenant_name)
        db_name = self._db_name(tenant_name)

        # Connect to postgres (maintenance DB) to create the new database.
        admin_engine = create_async_engine(
            self._base_url + "postgres",
            isolation_level="AUTOCOMMIT",
            **self._engine_kwargs,
        )
        try:
            async with admin_engine.connect() as conn:
                result = await conn.execute(
                    text("SELECT 1 FROM pg_database WHERE datname = :name"),
                    {"name": db_name},
                )
                if result.scalar():
                    return {"tenant": tenant_name, "database": db_name, "created": False, "reason": "already exists"}

                # CREATE DATABASE cannot run inside a transaction; use AUTOCOMMIT.
                await conn.execute(text(f'CREATE DATABASE "{db_name}"'))
        finally:
            await admin_engine.dispose()

        logger.info("Created database '%s' for tenant '%s'", db_name, tenant_name)
        return {"tenant": tenant_name, "database": db_name, "created": True}

    async def destroy_tenant(self, tenant_name: str) -> dict:
        validate_tenant_name(tenant_name)
        db_name = self._db_name(tenant_name)

        # Dispose cached engine first so connections are closed.
        async with self._lock:
            engine = self._engines.pop(tenant_name, None)
        if engine:
            await engine.dispose()

        admin_engine = create_async_engine(
            self._base_url + "postgres",
            isolation_level="AUTOCOMMIT",
            **self._engine_kwargs,
        )
        try:
            async with admin_engine.connect() as conn:
                # Terminate any remaining connections to the tenant DB.
                await conn.execute(
                    text(
                        "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                        "WHERE datname = :name AND pid <> pg_backend_pid()"
                    ),
                    {"name": db_name},
                )
                await conn.execute(text(f'DROP DATABASE IF EXISTS "{db_name}"'))
        finally:
            await admin_engine.dispose()

        logger.info("Dropped database '%s' for tenant '%s'", db_name, tenant_name)
        return {"tenant": tenant_name, "database": db_name, "destroyed": True}

    async def get_all_tenants(self) -> List[str]:
        """Return tenant names derived from all databases matching the prefix."""
        prefix = tk.tenant_db_name_prefix
        admin_engine = create_async_engine(
            self._base_url + "postgres",
            **self._engine_kwargs,
        )
        try:
            async with admin_engine.connect() as conn:
                result = await conn.execute(
                    text("SELECT datname FROM pg_database WHERE datname LIKE :pattern ORDER BY datname"),
                    {"pattern": f"{prefix}%"},
                )
                rows = result.fetchall()
        finally:
            await admin_engine.dispose()

        return [row[0][len(prefix):] for row in rows]

    # -- session factory -------------------------------------------------

    async def get_session(self, tenant_name: str = None) -> AsyncSession:
        """Return an AsyncSession connected to the tenant's database."""
        engine = get_current_engine()
        if engine is None:
            if not tenant_name:
                raise TenantSwitchError("No tenant engine in context and no tenant_name provided.")
            engine = await self._get_or_create_engine(tenant_name)

        factory = async_sessionmaker(engine, expire_on_commit=False)
        return factory()

    # -- internal --------------------------------------------------------

    def _db_name(self, tenant_name: str) -> str:
        return f"{tk.tenant_db_name_prefix}{tenant_name}"

    async def _get_or_create_engine(self, tenant_name: str) -> AsyncEngine:
        # Fast path — no lock needed for a read.
        if tenant_name in self._engines:
            return self._engines[tenant_name]

        async with self._lock:
            # Double-check after acquiring lock.
            if tenant_name in self._engines:
                return self._engines[tenant_name]

            db_name = self._db_name(tenant_name)
            engine = create_async_engine(
                self._base_url + db_name,
                **self._engine_kwargs,
            )
            self._engines[tenant_name] = engine
            logger.debug("Registered engine for tenant '%s' → database '%s'", tenant_name, db_name)
            return engine
