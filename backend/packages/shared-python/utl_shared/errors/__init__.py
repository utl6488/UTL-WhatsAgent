"""Domain exceptions and error-envelope mapping.

The full envelope format is documented in `backend/PLAN.md` §5.1:
    { "error": { "code": "...", "message": "...", "details": {...}, "correlation_id": "..." } }
"""

from __future__ import annotations


class UtlError(Exception):
    """Base for every domain error surfaced through the API.

    `code` is a stable dotted identifier (e.g. `kb.document.not_found`) that clients
    branch on; `message` is human-facing; `details` is optional structured context.
    """

    code: str = "internal.unknown"
    http_status: int = 500

    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        details: dict[str, object] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        if code is not None:
            self.code = code
        self.details = details or {}


class NotFoundError(UtlError):
    code = "resource.not_found"
    http_status = 404


class PermissionDeniedError(UtlError):
    code = "auth.permission_denied"
    http_status = 403


class ValidationError(UtlError):
    code = "request.validation_failed"
    http_status = 422


class TenantScopeMissingError(UtlError):
    """Raised when a repository or session is used without a tenant context."""

    code = "tenancy.scope_missing"
    http_status = 500
