"""
JWT token validation and tenant-scoped user lookup.

Adapted from django-tenantkit — no Django dependencies.
Uses asyncio-compatible TTL cache (in-process or Redis).
"""

import jwt
import logging
from datetime import datetime, timezone
from typing import Callable, Dict, List, Optional, Union

from fastapi_tenantkit.conf import settings as tk
from fastapi_tenantkit.exceptions import AuthenticationError, AuthServiceError, UserBlockedError
from fastapi_tenantkit.tenancy.context import get_current_tenant
from fastapi_tenantkit.auth.cache import TTLCache, cache_get, cache_set

logger = logging.getLogger(__name__)


class AuthUser:

    def __init__(
        self,
        secret_key: Optional[str] = None,
        algorithm: Optional[str] = None,
        cache_timeout: Optional[int] = None,
        user_loader: Optional[Callable] = None,
    ):
        """
        Parameters
        ----------
        secret_key:
            JWT secret (defaults to ``settings.jwt_secret_key``).
        algorithm:
            JWT algorithm (defaults to ``settings.jwt_algorithm``).
        cache_timeout:
            Cache TTL in seconds (defaults to ``settings.auth_cache_timeout``).
        user_loader:
            Optional async callable ``async (user_id: str, tenant_name: str) -> dict | None``.
            Called to load the user from your data store after token validation.
            If not provided, only token claims are returned (no DB lookup).
        """
        self.secret_key = secret_key or tk.jwt_secret_key
        self.algorithm = algorithm or tk.jwt_algorithm
        self.cache_timeout = cache_timeout or tk.auth_cache_timeout
        self._user_loader = user_loader
        # Per-instance cache so different AuthUser instances don't share state.
        # Falls back to Redis when settings.redis_url is set.
        self._cache = TTLCache()

    # -- public API ------------------------------------------------------

    async def validate_token(
        self, token: str, tenant_name: Optional[str] = None
    ) -> Optional[Dict]:
        """
        Validate a Bearer token and return user data dict.

        Raises AuthenticationError on invalid/expired tokens.
        """
        if not token:
            raise AuthenticationError("No token provided")

        tenant_name = self._resolve_tenant(tenant_name)
        cache_key = f"tk_auth_{tenant_name}_{hash(token)}"

        # Use Redis if configured, else per-instance in-process cache.
        if tk.redis_url:
            cached = await cache_get(cache_key)
        else:
            cached = await self._cache.get(cache_key)
        if cached:
            return cached

        user_data = await self._validate_and_process(token, tenant_name)
        ttl = self._compute_cache_ttl(token)
        if tk.redis_url:
            await cache_set(cache_key, user_data, ttl)
        else:
            await self._cache.set(cache_key, user_data, ttl)
        return user_data

    async def get_user_info(self, request) -> Optional[Dict]:
        """Extract Bearer token from request and validate it."""
        token = self._extract_token(request)
        if not token:
            return None
        return await self.validate_token(token)

    def has_role(self, user_data: Dict, allowed_roles: Union[str, List[str]]) -> bool:
        user_roles = user_data.get("roles", [])
        if isinstance(user_roles, str):
            user_roles = [user_roles]
        if isinstance(allowed_roles, str):
            allowed_roles = [allowed_roles]
        return any(r in user_roles for r in allowed_roles)

    def has_permission(self, user_data: Dict, permission: str) -> bool:
        return permission in user_data.get("permissions", [])

    # -- internal --------------------------------------------------------

    def _resolve_tenant(self, tenant_name: Optional[str]) -> str:
        if not tenant_name:
            tenant_name = get_current_tenant()
        if not tenant_name:
            raise AuthenticationError("No tenant context available for authentication")
        return tenant_name

    def _extract_token(self, request) -> Optional[str]:
        """Extract Bearer token from Authorization header (Starlette/FastAPI request)."""
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            return auth_header.split(" ", 1)[1]
        return None

    async def _validate_and_process(self, token: str, tenant_name: str) -> Dict:
        try:
            payload = self._decode(token)
            self._check_expiry(payload)
            self._check_tenant_claim(payload, tenant_name)
            user_id = payload.get("user_id") or payload.get("sub")
            if not user_id:
                raise AuthenticationError("No user_id found in token")
            return await self._build_user_data(user_id, payload, tenant_name)
        except jwt.InvalidTokenError:
            raise AuthenticationError("Invalid token")
        except (UserBlockedError, AuthenticationError):
            raise
        except Exception as e:
            raise AuthenticationError(f"Token validation failed: {e}")

    def _decode(self, token: str) -> Dict:
        try:
            return jwt.decode(token, self.secret_key, algorithms=[self.algorithm])
        except jwt.ExpiredSignatureError:
            raise AuthenticationError("Token has expired")
        except jwt.InvalidSignatureError:
            raise AuthenticationError("Invalid token signature")
        except jwt.InvalidTokenError:
            raise AuthenticationError("Invalid token")

    @staticmethod
    def _check_expiry(payload: Dict) -> None:
        exp = payload.get("exp")
        if exp and datetime.fromtimestamp(exp, tz=timezone.utc) < datetime.now(timezone.utc):
            raise AuthenticationError("Token has expired")

    @staticmethod
    def _check_tenant_claim(payload: Dict, tenant_name: str) -> None:
        token_tenant = payload.get("tenant")
        if token_tenant and token_tenant != tenant_name:
            raise AuthenticationError("Token does not belong to this tenant")

    def _compute_cache_ttl(self, token: str) -> int:
        """Cap cache TTL to the token's remaining lifetime."""
        try:
            payload = jwt.decode(token, self.secret_key, algorithms=[self.algorithm])
            exp = payload.get("exp")
            if exp:
                remaining = exp - datetime.now(timezone.utc).timestamp()
                return min(self.cache_timeout, max(0, int(remaining)))
        except Exception:
            pass
        return self.cache_timeout

    async def _build_user_data(self, user_id: str, payload: Dict, tenant_name: str) -> Dict:
        data: Dict = {"id": user_id, "token_claims": payload, "tenant": tenant_name}

        if self._user_loader:
            try:
                db_user = await self._user_loader(user_id, tenant_name)
            except Exception as e:
                logger.error("user_loader raised an exception: %s", e, exc_info=True)
                raise AuthServiceError(f"Failed to load user: {e}") from e

            if db_user is None:
                raise AuthenticationError("User not found in tenant database")
            if isinstance(db_user, dict) and db_user.get("is_blocked"):
                raise UserBlockedError("User is blocked")

            data.update(db_user)

        # Always include roles/permissions (from token claims if not set by user_loader).
        data.setdefault("roles", payload.get("roles", []))
        data.setdefault("permissions", payload.get("permissions", []))
        return data


# -- singleton & proxy ---------------------------------------------------

_instance: Optional[AuthUser] = None


def init_auth(
    secret_key: Optional[str] = None,
    algorithm: Optional[str] = None,
    cache_timeout: Optional[int] = None,
    user_loader: Optional[Callable] = None,
) -> AuthUser:
    """Initialise the global AuthUser singleton. Call once at app startup."""
    global _instance
    _instance = AuthUser(
        secret_key=secret_key,
        algorithm=algorithm,
        cache_timeout=cache_timeout,
        user_loader=user_loader,
    )
    return _instance


def get_auth_user() -> AuthUser:
    global _instance
    if _instance is None:
        _instance = AuthUser()
    return _instance


class _AuthUserProxy:
    def __getattr__(self, name):
        return getattr(get_auth_user(), name)

    def __call__(self, *args, **kwargs):
        return get_auth_user()


auth_user = _AuthUserProxy()
