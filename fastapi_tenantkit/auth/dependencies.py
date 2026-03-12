"""
FastAPI dependency injection for authentication and tenant context.

Usage:

    from fastapi_tenantkit.auth.dependencies import require_auth, optional_auth, CurrentUser

    @router.get("/me")
    async def me(user: CurrentUser):
        return user

    @router.get("/public")
    async def public(user: OptionalUser):
        return {"authenticated": user is not None}
"""

from typing import Annotated, Dict, Optional

from fastapi import Depends, HTTPException, Request, status

from fastapi_tenantkit.auth.jwt import get_auth_user
from fastapi_tenantkit.exceptions import AuthenticationError, UserBlockedError
from fastapi_tenantkit.tenancy.context import get_current_tenant


async def _get_token(request: Request) -> Optional[str]:
    auth = request.headers.get("Authorization", "")
    if auth.startswith("Bearer "):
        return auth.split(" ", 1)[1]
    return None


async def require_auth(request: Request) -> Dict:
    """
    Dependency that requires a valid JWT token.

    Raises HTTP 401 if no valid token is present.
    Raises HTTP 403 if the user is blocked.
    """
    token = await _get_token(request)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "AUTHENTICATION_REQUIRED", "message": "Authentication required."},
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        user_data = await get_auth_user().validate_token(token)
    except UserBlockedError:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "ACCOUNT_BLOCKED", "message": "Account has been blocked."},
        )
    except AuthenticationError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "AUTHENTICATION_ERROR", "message": str(e)},
            headers={"WWW-Authenticate": "Bearer"},
        )

    return user_data


async def optional_auth(request: Request) -> Optional[Dict]:
    """
    Dependency that attempts JWT validation but does not require it.

    Returns user data dict if a valid token is present, None otherwise.
    """
    token = await _get_token(request)
    if not token:
        return None

    try:
        return await get_auth_user().validate_token(token)
    except (AuthenticationError, UserBlockedError):
        return None


async def require_tenant(request: Request) -> str:
    """
    Dependency that requires a resolved tenant in the context.

    Raises HTTP 400 if no tenant is active.
    """
    tenant = get_current_tenant()
    if not tenant:
        from fastapi_tenantkit.conf import settings as tk
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "MISSING_TENANT",
                "message": f"Missing {tk.tenant_header_name} header.",
            },
        )
    return tenant


# -- Annotated aliases for cleaner signatures ----------------------------

CurrentUser = Annotated[Dict, Depends(require_auth)]
OptionalUser = Annotated[Optional[Dict], Depends(optional_auth)]
CurrentTenant = Annotated[str, Depends(require_tenant)]
