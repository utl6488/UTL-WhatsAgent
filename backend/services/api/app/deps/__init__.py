"""FastAPI dependencies: DB sessions, current-user, permission checks."""

from app.deps.auth import (
    AuthenticatedUser,
    get_current_user,
    get_optional_current_user,
    require,
)
from app.deps.db import get_tenant_session
from app.deps.services import (
    get_auth_service,
    get_email_sender,
    get_invite_service,
    get_jwt_service,
    get_password_hasher,
    get_refresh_token_service,
    get_system_session,
)

__all__ = [
    "AuthenticatedUser",
    "get_auth_service",
    "get_current_user",
    "get_email_sender",
    "get_invite_service",
    "get_jwt_service",
    "get_optional_current_user",
    "get_password_hasher",
    "get_refresh_token_service",
    "get_system_session",
    "get_tenant_session",
    "require",
]
