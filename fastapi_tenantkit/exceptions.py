"""
All exceptions for fastapi-tenantkit.

    from fastapi_tenantkit.exceptions import AuthenticationError, TenantRequiredError
"""


# --- Authentication ---

class AuthenticationError(Exception):
    """Invalid/expired token or user not found."""

class AuthorizationError(Exception):
    """Authenticated user lacks required permissions."""

class AuthServiceError(Exception):
    """Auth service unavailable or returned an unexpected error."""

class UserBlockedError(Exception):
    """Blocked user attempted to authenticate."""


# --- Tenancy ---

class TenantRequiredError(Exception):
    """Tenant context required but not present."""

class TenantNotFoundError(Exception):
    """Tenant could not be resolved from the request."""

class TenantSwitchError(Exception):
    """Switching to a tenant schema/database failed."""
