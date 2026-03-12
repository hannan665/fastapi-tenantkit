"""
Centralized configuration for fastapi-tenantkit.

Reads from environment variables (with TENANTKIT_ prefix) or can be
configured programmatically:

    from fastapi_tenantkit.conf import settings
    settings.configure(tenant_db_mode="database", database_url="postgresql+asyncpg://...")

Environment variables take the form TENANTKIT_<FIELD_NAME> (uppercase).
Example: TENANTKIT_TENANT_DB_MODE=schema
"""

from typing import List, Optional
from pydantic_settings import BaseSettings
from pydantic import Field


class TenantKitSettings(BaseSettings):

    model_config = {"env_prefix": "TENANTKIT_", "case_sensitive": False}

    # -- Database ----------------------------------------------------------

    tenant_db_mode: str = Field(
        default="schema",
        description="'schema' (PostgreSQL schema per tenant) or 'database' (separate DB per tenant).",
    )
    database_url: str = Field(
        default="",
        description="Default SQLAlchemy async database URL (postgresql+asyncpg://...).",
    )
    tenant_db_name_prefix: str = Field(
        default="tenant_",
        description="Prefix for per-tenant database names in 'database' mode.",
    )
    public_schema_name: str = Field(
        default="public",
        description="PostgreSQL schema name for shared/public tables.",
    )

    # -- Tenant Resolution -------------------------------------------------

    tenant_header_name: str = Field(
        default="X-Tenant",
        description="HTTP header used to identify the tenant.",
    )
    require_tenant_by_default: bool = Field(
        default=True,
        description="Return 400 if tenant cannot be resolved (unless path is exempt).",
    )
    tenant_exempt_paths: List[str] = Field(
        default=["/health", "/metrics", "/docs", "/redoc", "/openapi.json"],
        description="Path prefixes that bypass tenant resolution.",
    )
    tenant_resolution_fallback_enabled: bool = Field(
        default=True,
        description="Allow X-Tenant header resolution (disable to force domain-only resolution).",
    )

    # -- Tenant Model (optional, for domain/schema lookup) -----------------

    tenant_table_name: str = Field(
        default="tenants",
        description="Name of the tenants table for schema/domain lookups.",
    )
    domain_table_name: str = Field(
        default="domains",
        description="Name of the domains table for domain-based tenant resolution.",
    )

    # -- Authentication ----------------------------------------------------

    jwt_secret_key: str = Field(
        default="",
        description="Secret key for JWT verification.",
    )
    jwt_algorithm: str = Field(
        default="HS256",
        description="JWT signing algorithm.",
    )
    auth_cache_timeout: int = Field(
        default=300,
        description="JWT validation cache TTL in seconds.",
    )
    require_auth_by_default: bool = Field(
        default=True,
        description="Return 401 if no valid token provided (unless path is exempt/optional).",
    )
    auth_exempt_paths: List[str] = Field(
        default=["/health", "/metrics", "/docs", "/redoc", "/openapi.json"],
        description="Path prefixes that bypass JWT authentication.",
    )
    auth_optional_paths: List[str] = Field(
        default=[],
        description="Path prefixes where auth is attempted but not required.",
    )

    # -- Redis (optional cache backend) ------------------------------------

    redis_url: Optional[str] = Field(
        default=None,
        description="Redis URL for distributed token caching (e.g. redis://localhost:6379/0). "
                    "If unset, falls back to in-process TTL dict.",
    )


# Module-level singleton — import this everywhere.
settings = TenantKitSettings()
