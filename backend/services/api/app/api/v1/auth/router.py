"""/auth routes.

`login` / `refresh` / `logout` mutate state through `AuthService`; `me` reads only
from the verified JWT claims (no DB round trip needed for Phase 3).
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.auth.schemas import (
    ForgotPasswordRequest,
    LoginRequest,
    LogoutRequest,
    MeResponse,
    RefreshRequest,
    RegisterRequest,
    RegisterResponse,
    ResetPasswordRequest,
    TokenResponse,
)
from app.core.settings import get_settings
from app.deps.auth import AuthenticatedUser, get_current_user, get_optional_current_user
from app.deps.services import (
    get_auth_service,
    get_email_sender,
    get_password_reset_service,
    get_registration_service,
    get_system_session,
)
from app.email.sender import EmailSender
from app.email.templates import render_password_reset_email
from app.services.audit import record_audit
from app.services.auth_service import (
    AuthService,
    InactiveUserError,
    InvalidCredentialsError,
)
from app.services.password_reset_service import (
    PasswordResetAlreadyUsedError,
    PasswordResetExpiredError,
    PasswordResetInvalidError,
    PasswordResetService,
)
from app.services.refresh_token_service import (
    RefreshTokenInvalidError,
    RefreshTokenReuseError,
)
from app.services.registration_service import (
    OwnerRoleMissingError,
    RegistrationError,
    RegistrationService,
)

router = APIRouter(prefix="/auth", tags=["auth"])


def _bad_credentials() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail={
            "error": {
                "code": "auth.credentials.invalid",
                "message": "Invalid email or password",
            }
        },
    )


def _inactive_user() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail={
            "error": {
                "code": "auth.user.inactive",
                "message": "User is not active",
            }
        },
    )


def _client_ip(request: Request) -> str | None:
    # X-Forwarded-For handling arrives with the trusted-proxy middleware in Phase 5.
    return request.client.host if request.client else None


@router.post("/register", response_model=RegisterResponse, status_code=status.HTTP_201_CREATED)
async def register(
    payload: RegisterRequest,
    request: Request,
    service: Annotated[RegistrationService, Depends(get_registration_service)],
    session: Annotated[AsyncSession, Depends(get_system_session)],
) -> RegisterResponse:
    try:
        result = await service.register(
            session,
            company_name=payload.company_name,
            company_slug=payload.company_slug,
            owner_email=payload.owner_email,
            owner_password=payload.owner_password,
            owner_full_name=payload.owner_full_name,
        )
    except OwnerRoleMissingError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "error": {
                    "code": "auth.register.owner_role_missing",
                    "message": "System role catalog is not seeded; contact support.",
                }
            },
        ) from exc
    except RegistrationError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"error": {"code": "auth.register.conflict", "message": str(exc)}},
        ) from exc

    record_audit(
        session,
        company_id=result.company_id,
        actor_user_id=result.owner_user_id,
        action="auth.register",
        resource_type="company",
        resource_id=str(result.company_id),
        details={"slug": result.slug},
        ip=_client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )

    return RegisterResponse(
        company_id=result.company_id,
        company_slug=result.slug,
        owner_user_id=result.owner_user_id,
    )


@router.post("/login", response_model=TokenResponse)
async def login(
    payload: LoginRequest,
    request: Request,
    service: Annotated[AuthService, Depends(get_auth_service)],
    session: Annotated[AsyncSession, Depends(get_system_session)],
) -> TokenResponse:
    try:
        result = await service.login(
            session,
            email=payload.email,
            password=payload.password,
            user_agent=request.headers.get("user-agent"),
            ip=_client_ip(request),
        )
    except InvalidCredentialsError as exc:
        raise _bad_credentials() from exc
    except InactiveUserError as exc:
        raise _inactive_user() from exc

    return TokenResponse(
        access_token=result.access_token,
        refresh_token=result.refresh_token,
        access_expires_at=datetime.fromtimestamp(result.access_claims.exp, tz=UTC),
        refresh_expires_at=result.refresh_expires_at,
    )


@router.post("/refresh", response_model=TokenResponse)
async def refresh(
    payload: RefreshRequest,
    request: Request,
    service: Annotated[AuthService, Depends(get_auth_service)],
    session: Annotated[AsyncSession, Depends(get_system_session)],
) -> TokenResponse:
    try:
        result = await service.refresh(
            session,
            refresh_token=payload.refresh_token,
            user_agent=request.headers.get("user-agent"),
            ip=_client_ip(request),
        )
    except RefreshTokenReuseError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "error": {
                    "code": "auth.refresh.reuse_detected",
                    "message": "Refresh token has already been used. Family revoked.",
                }
            },
        ) from exc
    except RefreshTokenInvalidError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"error": {"code": "auth.refresh.invalid", "message": str(exc)}},
        ) from exc
    except InactiveUserError as exc:
        raise _inactive_user() from exc

    return TokenResponse(
        access_token=result.access_token,
        refresh_token=result.refresh_token,
        access_expires_at=datetime.fromtimestamp(result.access_claims.exp, tz=UTC),
        refresh_expires_at=result.refresh_expires_at,
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    payload: LogoutRequest,
    request: Request,
    service: Annotated[AuthService, Depends(get_auth_service)],
    session: Annotated[AsyncSession, Depends(get_system_session)],
    caller: Annotated[AuthenticatedUser | None, Depends(get_optional_current_user)],
) -> None:
    await service.logout(
        session,
        refresh_token=payload.refresh_token,
        actor_user_id=caller.user_id if caller else None,
        company_id=caller.company_id if caller else None,
        ip=_client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )


@router.get("/me", response_model=MeResponse)
async def me(
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
) -> MeResponse:
    return MeResponse(
        user_id=user.user_id,
        company_id=user.company_id,
        roles=list(user.roles),
        perms=list(user.perms),
    )


@router.post("/forgot-password", status_code=status.HTTP_202_ACCEPTED)
async def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    service: Annotated[PasswordResetService, Depends(get_password_reset_service)],
    session: Annotated[AsyncSession, Depends(get_system_session)],
    email_sender: Annotated[EmailSender, Depends(get_email_sender)],
) -> dict[str, str]:
    # Always 202 regardless of whether the email matched a live user — avoids account
    # enumeration. The audit row + email dispatch only happen on the happy path.
    issued = await service.issue(
        session,
        email=payload.email,
        ip=_client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )

    if issued is not None:
        settings = get_settings()
        reset_url = f"{settings.password_reset_url_base.rstrip('/')}?token={issued.token}"
        email_sender.send(
            render_password_reset_email(
                to=payload.email,
                reset_url=reset_url,
                expires_in_hours=settings.password_reset_token_ttl_hours,
            )
        )

    return {"status": "accepted"}


@router.post("/reset-password", status_code=status.HTTP_204_NO_CONTENT)
async def reset_password(
    payload: ResetPasswordRequest,
    request: Request,
    service: Annotated[PasswordResetService, Depends(get_password_reset_service)],
    session: Annotated[AsyncSession, Depends(get_system_session)],
) -> None:
    try:
        result = await service.consume(session, token=payload.token, new_password=payload.password)
    except (PasswordResetInvalidError, PasswordResetAlreadyUsedError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "error": {
                    "code": "auth.password_reset.invalid",
                    "message": "Reset token is invalid or has already been used.",
                }
            },
        ) from exc
    except PasswordResetExpiredError as exc:
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail={
                "error": {
                    "code": "auth.password_reset.expired",
                    "message": "Reset token has expired; request a new one.",
                }
            },
        ) from exc

    record_audit(
        session,
        company_id=result.company_id,
        actor_user_id=result.user_id,
        action="auth.password_reset",
        resource_type="user",
        resource_id=str(result.user_id),
        details={"email": result.email},
        ip=_client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )


__all__ = ["router"]
