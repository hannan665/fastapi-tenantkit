"""
Authentication ASGI middleware.

Add to your FastAPI app after TenantMiddleware:

    from fastapi_tenantkit.auth.middleware import AuthMiddleware
    app.add_middleware(AuthMiddleware)

Sets ``request.state.user_info`` on every request.
"""

import logging
from typing import Callable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response, JSONResponse

from fastapi_tenantkit.conf import settings as tk
from fastapi_tenantkit.auth.jwt import get_auth_user
from fastapi_tenantkit.exceptions import AuthenticationError, UserBlockedError

logger = logging.getLogger(__name__)


def _json_error(code: str, message: str, hint: str = "", status: int = 401) -> JSONResponse:
    return JSONResponse(
        {
            "success": False,
            "code": code,
            "error": {"message": message, "hint": hint},
        },
        status_code=status,
    )


def _is_exempt(path: str) -> bool:
    return any(path.startswith(p) for p in tk.auth_exempt_paths)


def _is_optional(path: str) -> bool:
    return any(path.startswith(p) for p in tk.auth_optional_paths)


class AuthMiddleware(BaseHTTPMiddleware):
    """
    JWT authentication middleware.

    Validates the Authorization: Bearer <token> header and sets
    ``request.state.user_info`` with the decoded user data.

    Blocked users are rejected with 403.
    """

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        path = request.url.path

        if _is_exempt(path):
            request.state.user_info = None
            return await call_next(request)

        optional = _is_optional(path)

        try:
            user_info = await get_auth_user().get_user_info(request)
        except UserBlockedError:
            return _json_error("ACCOUNT_BLOCKED", "Account has been blocked.", status=403)
        except AuthenticationError as e:
            msg = str(e)
            code, message = self._map_error(msg)
            if optional:
                request.state.user_info = None
                return await call_next(request)
            return _json_error(code, message, msg)
        except Exception:
            logger.exception("Unexpected error during authentication")
            return _json_error("INTERNAL_ERROR", "Internal authentication error.", status=500)

        if user_info is None and tk.require_auth_by_default and not optional:
            return _json_error(
                "AUTHENTICATION_REQUIRED",
                "Authentication required.",
                "Provide a valid Authorization header with Bearer token.",
            )

        self._set_state(request, user_info)
        return await call_next(request)

    @staticmethod
    def _set_state(request: Request, user_info) -> None:
        request.state.user_info = user_info
        if user_info:
            request.state.user_id = user_info.get("id")
            request.state.user_email = user_info.get("email")
            request.state.user_roles = user_info.get("roles", [])
            request.state.user_permissions = user_info.get("permissions", [])
        else:
            request.state.user_id = None
            request.state.user_email = None
            request.state.user_roles = []
            request.state.user_permissions = []

    @staticmethod
    def _map_error(msg: str):
        mappings = {
            "Token has expired": ("TOKEN_EXPIRED", "Token has expired."),
            "Invalid token signature": ("INVALID_SIGNATURE", "Invalid token signature."),
            "Invalid token": ("INVALID_TOKEN", "Invalid authentication token."),
            "User not found in tenant database": ("USER_NOT_FOUND", "User not found."),
            "User is blocked": ("ACCOUNT_BLOCKED", "Account has been blocked."),
        }
        for key, (code, message) in mappings.items():
            if key in msg:
                return code, message
        return "AUTHENTICATION_ERROR", "Authentication failed."


class BlockedUserMiddleware(BaseHTTPMiddleware):
    """
    Prevents blocked users from accessing the service.

    Requires AuthMiddleware to run first (reads request.state.user_info).
    """

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        path = request.url.path
        skip = set(tk.auth_exempt_paths) | set(tk.auth_optional_paths)
        if any(path.startswith(p) for p in skip):
            return await call_next(request)

        user_info = getattr(request.state, "user_info", None)
        if isinstance(user_info, dict) and user_info.get("is_blocked"):
            logger.warning(
                "Blocked user %s attempted access to %s",
                user_info.get("id", "?"),
                path,
            )
            return JSONResponse(
                {
                    "detail": "Your account has been blocked. Please contact support.",
                    "code": "USER_BLOCKED",
                },
                status_code=403,
            )

        return await call_next(request)
