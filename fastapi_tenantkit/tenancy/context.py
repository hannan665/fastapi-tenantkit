"""
Tenant context storage using contextvars.

Stores the current tenant name, schema, engine, and request per async task.
Uses contextvars instead of threading.local for ASGI/async compatibility.
"""

import contextvars
from typing import Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncEngine

_tenant_name: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar(
    "tenant_name", default=None
)
_tenant_schema: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar(
    "tenant_schema", default=None
)
_tenant_engine: contextvars.ContextVar[Optional["AsyncEngine"]] = contextvars.ContextVar(
    "tenant_engine", default=None
)
_request: contextvars.ContextVar = contextvars.ContextVar("request", default=None)


# -- tenant name ---------------------------------------------------------

def set_current_tenant(tenant_name: str) -> None:
    _tenant_name.set(tenant_name)


def get_current_tenant() -> Optional[str]:
    return _tenant_name.get()


# -- schema (schema mode) ------------------------------------------------

def set_current_schema(schema: str) -> None:
    _tenant_schema.set(schema)


def get_current_schema() -> Optional[str]:
    return _tenant_schema.get()


# -- engine (database mode) ----------------------------------------------

def set_current_engine(engine: "AsyncEngine") -> None:
    _tenant_engine.set(engine)


def get_current_engine() -> Optional["AsyncEngine"]:
    return _tenant_engine.get()


# -- request -------------------------------------------------------------

def set_current_request(request) -> None:
    _request.set(request)


def get_current_request():
    return _request.get()


# -- clear ---------------------------------------------------------------

def clear_context() -> None:
    _tenant_name.set(None)
    _tenant_schema.set(None)
    _tenant_engine.set(None)
    _request.set(None)
