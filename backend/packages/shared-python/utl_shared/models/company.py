"""Root tenant record.

`companies` is the anchor for all `TenantMixin` rows. It is *not* itself a `TenantMixin`
subclass — the row's own `id` column IS the tenant identifier.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import Enum as SAEnum
from sqlalchemy import ForeignKey, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from utl_shared.models._types import jsonb_type
from utl_shared.models.base import Base, SoftDeleteMixin, TimestampMixin, uuid_pk
from utl_shared.models.enums import COMPANY_STATUS_ENUM, CompanyStatus


class Company(Base, TimestampMixin, SoftDeleteMixin):
    """Tenant. `slug` is the human-friendly identifier used in URLs / support."""

    __tablename__ = "companies"

    id: Mapped[Any] = uuid_pk()
    slug: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    plan_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("billing_plans.id", ondelete="RESTRICT"),
        nullable=True,
    )
    status: Mapped[CompanyStatus] = mapped_column(
        SAEnum(
            CompanyStatus,
            name=COMPANY_STATUS_ENUM,
            values_callable=lambda enum: [m.value for m in enum],
            create_type=False,
        ),
        nullable=False,
        default=CompanyStatus.TRIAL,
        server_default=CompanyStatus.TRIAL.value,
    )
    settings: Mapped[dict[str, Any]] = mapped_column(
        jsonb_type(), nullable=False, server_default="{}", default=dict
    )


__all__ = ["Company"]
