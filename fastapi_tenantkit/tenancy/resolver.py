"""
Tenant resolution from HTTP requests.

Supports X-Tenant header (direct schema/name lookup) and host domain resolution.
Resolution priority:
    1. X-Tenant header value  →  domain table lookup, then direct name match
    2. Host header            →  domain table lookup
"""

import logging
from typing import Optional, Tuple

from sqlalchemy import text

from fastapi_tenantkit.conf import settings as tk

logger = logging.getLogger(__name__)


class TenantResolver:
    """
    Synchronous tenant resolver — reads only from the X-Tenant header.

    For domain-based resolution (requiring a database lookup), use
    ``AsyncTenantResolver`` instead and configure your middleware to use it.
    """

    def resolve(self, request) -> Tuple[Optional[str], Optional[str]]:
        """
        Resolve tenant from request header.

        Returns:
            (tenant_name, resolution_method)
            resolution_method: 'x-tenant' | None
        """
        x_tenant = request.headers.get(tk.tenant_header_name, "").strip().lower()
        if x_tenant:
            return x_tenant, "x-tenant"
        return None, None


class AsyncTenantResolver:
    """
    Async variant that performs database lookups for domain-to-tenant mapping.

    Uses the configured engine to query the domains/tenants tables.
    """

    async def resolve(self, request, engine) -> Tuple[Optional[str], Optional[str]]:
        """
        Resolve tenant from request with DB lookups.

        Returns:
            (tenant_name, resolution_method)
        """
        x_tenant = ""
        if tk.tenant_resolution_fallback_enabled:
            x_tenant = request.headers.get(tk.tenant_header_name, "").strip().lower()

        if x_tenant:
            # Try domain lookup first, then treat as direct tenant name.
            name = await self._lookup_domain(engine, x_tenant)
            if name:
                return name, "x-tenant-domain"
            # Treat header value as direct tenant name (schema_name).
            return x_tenant, "x-tenant-schema"

        host = request.headers.get("host", "")
        domain = host.split(":")[0] if ":" in host else host
        if domain:
            name = await self._lookup_domain(engine, domain)
            if name:
                return name, "domain"

        return None, None

    async def _lookup_domain(self, engine, domain: str) -> Optional[str]:
        try:
            async with engine.connect() as conn:
                result = await conn.execute(
                    text(
                        f"SELECT t.schema_name FROM {tk.domain_table_name} d "
                        f"JOIN {tk.tenant_table_name} t ON t.id = d.tenant_id "
                        "WHERE d.domain = :domain LIMIT 1"
                    ),
                    {"domain": domain},
                )
                row = result.fetchone()
                return row[0] if row else None
        except Exception:
            logger.debug("Domain lookup failed for '%s'", domain, exc_info=True)
            return None
