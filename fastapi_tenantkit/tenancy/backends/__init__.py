"""
Backend factory.

    from fastapi_tenantkit.tenancy.backends import get_backend, init_backend

Call ``init_backend(engine_or_url)`` once at app startup; then use
``get_backend()`` anywhere to get the configured singleton.
"""

from typing import Optional, Union

from fastapi_tenantkit.conf import settings as tk
from fastapi_tenantkit.tenancy.backends.base import BaseTenantBackend

_backend: Optional[BaseTenantBackend] = None


def init_backend(
    engine_or_url,
    mode: Optional[str] = None,
    **kwargs,
) -> BaseTenantBackend:
    """
    Initialise and register the global backend singleton.

    Parameters
    ----------
    engine_or_url:
        - ``schema`` mode: an existing ``AsyncEngine`` instance.
        - ``database`` mode: a base database URL string
          (without the database name, e.g. ``postgresql+asyncpg://user:pass@host/``).
    mode:
        ``'schema'`` or ``'database'``. Defaults to ``settings.tenant_db_mode``.
    **kwargs:
        Extra keyword arguments passed to the backend constructor
        (e.g. ``engine_kwargs={"pool_size": 5}``).
    """
    global _backend

    resolved_mode = mode or tk.tenant_db_mode

    if resolved_mode == "schema":
        from fastapi_tenantkit.tenancy.backends.schema import SchemaBackend
        _backend = SchemaBackend(engine_or_url, **kwargs)
    elif resolved_mode == "database":
        from fastapi_tenantkit.tenancy.backends.database import DatabaseBackend
        _backend = DatabaseBackend(engine_or_url, **kwargs)
    else:
        raise ValueError(f"Unknown tenant_db_mode: '{resolved_mode}'. Use 'schema' or 'database'.")

    return _backend


def get_backend() -> BaseTenantBackend:
    """Return the configured backend singleton. Raises if not initialised."""
    if _backend is None:
        raise RuntimeError(
            "fastapi-tenantkit backend is not initialised. "
            "Call fastapi_tenantkit.tenancy.backends.init_backend() at app startup."
        )
    return _backend
