"""Company + owner registration.

Creates a company row, then a first user (marked ACTIVE, given the `owner` system
role). Attaches the tenant to a default billing plan if one exists (usually `free`,
seeded by 0002_seed_reference_data).
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from utl_shared.models import BillingPlan, Company, Role, User, UserRole
from utl_shared.models.enums import CompanyStatus, UserStatus

from app.security.password import PasswordHasher

_SLUG_RX = re.compile(r"[^a-z0-9-]+")


class RegistrationError(Exception):
    """Bad input or conflict (email already used, slug taken)."""


class OwnerRoleMissingError(RegistrationError):
    """The `owner` system role is not seeded — fatal misconfiguration."""


@dataclass(frozen=True, slots=True)
class RegisteredTenant:
    company_id: uuid.UUID
    owner_user_id: uuid.UUID
    owner_role_id: uuid.UUID
    slug: str


class RegistrationService:
    """Public-registration workflow.

    Not tenant-scoped by construction — the session used here MUST be a `SystemSession`
    (or the raw factory). We create the tenant, so no `company_id` exists yet.
    """

    def __init__(self, *, hasher: PasswordHasher) -> None:
        self._hasher = hasher

    async def register(
        self,
        session: AsyncSession,
        *,
        company_name: str,
        company_slug: str | None,
        owner_email: str,
        owner_password: str,
        owner_full_name: str | None,
        default_plan_code: str = "free",
    ) -> RegisteredTenant:
        slug = _slugify(company_slug or company_name)
        email = owner_email.strip().lower()

        # Uniqueness pre-checks — the DB unique constraints are the ultimate authority,
        # but pre-checking gives us clean 4xx codes instead of translating IntegrityError.
        clash_slug = (
            await session.scalars(
                select(Company)
                .where(Company.slug == slug)
                .execution_options(skip_tenant_filter=True)
            )
        ).one_or_none()
        if clash_slug is not None:
            raise RegistrationError(f"slug already in use: {slug}")

        owner_role = (
            await session.scalars(
                select(Role)
                .where(Role.name == "owner", Role.company_id.is_(None), Role.is_system)
                .execution_options(skip_tenant_filter=True)
            )
        ).one_or_none()
        if owner_role is None:
            raise OwnerRoleMissingError("owner system role not seeded")

        plan = (
            await session.scalars(
                select(BillingPlan)
                .where(BillingPlan.code == default_plan_code)
                .execution_options(skip_tenant_filter=True)
            )
        ).one_or_none()

        company = Company(
            slug=slug,
            name=company_name.strip(),
            status=CompanyStatus.TRIAL,
            plan_id=plan.id if plan else None,
        )
        session.add(company)
        await session.flush()

        owner = User(
            company_id=company.id,
            email=email,
            full_name=(owner_full_name or "").strip() or None,
            password_hash=self._hasher.hash(owner_password),
            status=UserStatus.ACTIVE,
        )
        session.add(owner)
        await session.flush()

        session.add(UserRole(user_id=owner.id, role_id=owner_role.id))

        return RegisteredTenant(
            company_id=company.id,
            owner_user_id=owner.id,
            owner_role_id=owner_role.id,
            slug=slug,
        )


def _slugify(text: str) -> str:
    """URL-safe lowercase slug: strips punctuation, collapses runs of `-`."""

    lowered = text.strip().lower().replace(" ", "-")
    cleaned = _SLUG_RX.sub("-", lowered).strip("-")
    if not cleaned:
        raise RegistrationError("cannot derive a slug from empty input")
    return re.sub(r"-+", "-", cleaned)


__all__ = [
    "OwnerRoleMissingError",
    "RegisteredTenant",
    "RegistrationError",
    "RegistrationService",
]
