"""
Tenant resolution ASGI middleware.

Add to your FastAPI app:

    from fastapi_tenantkit.tenancy.middleware import TenantMiddleware
    app.add_middleware(TenantMiddleware)

The middleware resolves the tenant from the X-Tenant header (or host domain),
activates the backend, and always clears the context in a finally block.
"""

import logging
import json
from typing import Callable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response, JSONResponse
from starlette.types import ASGIApp

from fastapi_tenantkit.conf import settings as tk
from fastapi_tenantkit.tenancy.backends import get_backend
from fastapi_tenantkit.tenancy.context import set_current_request, clear_context
from fastapi_tenantkit.tenancy.resolver import TenantResolver
from fastapi_tenantkit.tenancy.backends.base import validate_tenant_name

logger = logging.getLogger(__name__)

_resolver = TenantResolver()


def _json_error(code: str, message: str, hint: str, status: int = 400) -> JSONResponse:
    return JSONResponse(
        {
            "success": False,
            "code": code,
            "error": {"message": message, "hint": hint},
        },
        status_code=status,
    )


def _is_exempt(path: str) -> bool:
    return any(path.startswith(p) for p in tk.tenant_exempt_paths)


class TenantMiddleware(BaseHTTPMiddleware):
    """
    Resolves the tenant on every request and activates the configured backend.

    Context is always cleared in a finally block, even when exceptions occur.
    """

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        clear_context()
        set_current_request(request)

        if _is_exempt(request.url.path):
            return await call_next(request)

        tenant_name, method = _resolver.resolve(request)

        if not tenant_name:
            if tk.require_tenant_by_default:
                return _json_error(
                    "MISSING_TENANT_HEADER",
                    f"Missing {tk.tenant_header_name} header.",
                    f"All requests must include a valid {tk.tenant_header_name} header.",
                )
            return await call_next(request)

        try:
            validate_tenant_name(tenant_name)
        except ValueError:
            return _json_error(
                "INVALID_TENANT_NAME",
                "Invalid tenant name format.",
                "Tenant name must contain only lowercase letters, numbers, hyphens, and underscores.",
            )

        try:
            backend = get_backend()
            await backend.activate(tenant_name)

            # Attach resolution info to request state for downstream use.
            request.state.tenant_name = tenant_name
            request.state.tenant_resolution_method = method

            response = await call_next(request)
            return response
        except Exception:
            logger.exception("Failed to activate tenant")
            return _json_error(
                "TENANT_SWITCH_ERROR",
                "Failed to switch to tenant.",
                "Please try again or contact support.",
                status=500,
            )
        finally:
            try:
                backend = get_backend()
                await backend.deactivate()
            except Exception:
                pass
            clear_context()
