"""
Abstract base class for tenant backends.
"""

import re
from abc import ABC, abstractmethod
from typing import List, Optional

from fastapi_tenantkit.tenancy.context import get_current_tenant, get_current_schema, get_current_engine

_SAFE_NAME_RE = re.compile(r'^[a-z0-9_-]+\Z')


def validate_tenant_name(name: str) -> None:
    """Raise ValueError if name contains characters unsafe for SQL identifiers."""
    if not name or not _SAFE_NAME_RE.match(name):
        raise ValueError(
            f"Invalid tenant name: must contain only lowercase letters, "
            "digits, hyphens, and underscores."
        )


class BaseTenantBackend(ABC):

    @abstractmethod
    async def activate(self, tenant_name: str) -> None:
        """Activate tenant context (set schema or register DB engine)."""

    @abstractmethod
    async def deactivate(self) -> None:
        """Clean up after request."""

    @abstractmethod
    async def create_tenant(self, tenant_name: str) -> dict:
        """Provision storage for a new tenant."""

    @abstractmethod
    async def destroy_tenant(self, tenant_name: str) -> dict:
        """Remove a tenant's storage."""

    @abstractmethod
    async def get_all_tenants(self) -> List[str]:
        """Return a list of all tenant identifiers."""

    # -- concrete helpers ------------------------------------------------

    def get_current_tenant(self) -> Optional[str]:
        return get_current_tenant()

    def get_current_schema(self) -> Optional[str]:
        return get_current_schema()

    def get_current_engine(self):
        return get_current_engine()
