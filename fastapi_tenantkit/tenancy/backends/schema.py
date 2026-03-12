"""
Schema-per-tenant backend using PostgreSQL search_path.

Each tenant gets its own PostgreSQL schema. The shared engine connects to
one database; tenant isolation is achieved by setting search_path on each
connection.

Usage:
    # In app startup
    from fastapi_tenantkit.tenancy.backends.schema import SchemaBackend
    backend = SchemaBackend(engine)

    # Session dependency
    from fastapi_tenantkit.tenancy.session import get_session
"""

import logging
from typing import List

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine, async_sessionmaker

from fastapi_tenantkit.conf import settings as tk
from fastapi_tenantkit.exceptions import TenantSwitchError
from fastapi_tenantkit.tenancy.backends.base import BaseTenantBackend, validate_tenant_name
from fastapi_tenantkit.tenancy.context import (
    set_current_tenant,
    set_current_schema,
    get_current_schema,
    clear_context,
)

logger = logging.getLogger(__name__)


class SchemaBackend(BaseTenantBackend):
    """
    PostgreSQL schema-per-tenant isolation.

    One shared async engine; tenant switch = SET search_path per-session.
    """

    def __init__(self, engine: AsyncEngine):
        self._engine = engine
        self._session_factory = async_sessionmaker(engine, expire_on_commit=False)

    # -- lifecycle -------------------------------------------------------

    async def activate(self, tenant_name: str) -> None:
        validate_tenant_name(tenant_name)
        set_current_tenant(tenant_name)
        set_current_schema(tenant_name)

    async def deactivate(self) -> None:
        clear_context()

    # -- provisioning ----------------------------------------------------

    async def create_tenant(self, tenant_name: str) -> dict:
        validate_tenant_name(tenant_name)
        # Must use a raw connection outside normal session to create a schema.
        async with self._engine.connect() as conn:
            await conn.execute(text(f'CREATE SCHEMA IF NOT EXISTS "{tenant_name}"'))
            await conn.commit()
        logger.info("Created schema '%s'", tenant_name)
        return {"tenant": tenant_name, "schema": tenant_name, "created": True}

    async def destroy_tenant(self, tenant_name: str) -> dict:
        validate_tenant_name(tenant_name)
        # CASCADE drops all objects within the schema.
        async with self._engine.connect() as conn:
            await conn.execute(text(f'DROP SCHEMA IF EXISTS "{tenant_name}" CASCADE'))
            await conn.commit()
        logger.info("Dropped schema '%s'", tenant_name)
        return {"tenant": tenant_name, "schema": tenant_name, "destroyed": True}

    async def get_all_tenants(self) -> List[str]:
        """Return all non-system schema names from pg_namespace."""
        async with self._engine.connect() as conn:
            result = await conn.execute(
                text(
                    "SELECT nspname FROM pg_namespace "
                    "WHERE nspname NOT IN ('public', 'pg_catalog', 'information_schema') "
                    "AND nspname NOT LIKE 'pg_%' "
                    "ORDER BY nspname"
                )
            )
            return [row[0] for row in result.fetchall()]

    # -- session factory -------------------------------------------------

    def get_session_factory(self, schema: str = None) -> async_sessionmaker:
        """Return a session factory that sets search_path for the given schema."""
        target_schema = schema or get_current_schema() or tk.public_schema_name

        # Wrap the engine to inject search_path on each new connection.
        engine = self._engine.execution_options(
            schema_translate_map={None: target_schema}
        )
        return async_sessionmaker(engine, expire_on_commit=False)

    async def get_session(self, schema: str = None) -> AsyncSession:
        """Return an AsyncSession with search_path set to the current tenant schema."""
        target_schema = schema or get_current_schema() or tk.public_schema_name
        validate_tenant_name(target_schema)

        session = self._session_factory()
        try:
            await session.execute(text(f'SET search_path TO "{target_schema}"'))
            return session
        except Exception as e:
            await session.close()
            raise TenantSwitchError(f"Failed to set search_path to '{target_schema}': {e}") from e
