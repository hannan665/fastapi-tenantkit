"""
FastAPI permission dependencies.

Usage:

    from fastapi_tenantkit.auth.permissions import require_role, require_permission

    @router.delete("/users/{id}")
    async def delete_user(
        user: CurrentUser,
        _: None = Depends(require_role("admin")),
    ):
        ...

    # Or composable:
    AdminOnly = Depends(require_role("admin"))
"""

from typing import Dict, List, Union

from fastapi import Depends, HTTPException, status

from fastapi_tenantkit.auth.dependencies import require_auth


def require_role(allowed_roles: Union[str, List[str]]):
    """
    Returns a FastAPI dependency that raises 403 if the user does not hold
    at least one of the specified roles.

    Usage:
        @router.get("/admin")
        async def admin(user: CurrentUser, _=Depends(require_role("admin"))):
            ...
    """
    if isinstance(allowed_roles, str):
        allowed_roles = [allowed_roles]

    async def _check(user: Dict = Depends(require_auth)) -> Dict:
        user_roles = user.get("roles", [])
        if isinstance(user_roles, str):
            user_roles = [user_roles]
        if not any(r in user_roles for r in allowed_roles):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "INSUFFICIENT_ROLE",
                    "message": f"One of the following roles is required: {allowed_roles}.",
                },
            )
        return user

    return _check


def require_permission(permission: str):
    """
    Returns a FastAPI dependency that raises 403 if the user does not hold
    the specified permission.
    """
    async def _check(user: Dict = Depends(require_auth)) -> Dict:
        if permission not in user.get("permissions", []):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "INSUFFICIENT_PERMISSION",
                    "message": f"Permission '{permission}' is required.",
                },
            )
        return user

    return _check


def require_superuser():
    """Dependency that requires is_superuser=True on the user data dict."""
    async def _check(user: Dict = Depends(require_auth)) -> Dict:
        if not user.get("is_superuser"):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={"code": "SUPERUSER_REQUIRED", "message": "Superuser access required."},
            )
        return user

    return _check


# -- Convenience instances -----------------------------------------------

SuperuserOnly = Depends(require_superuser())
