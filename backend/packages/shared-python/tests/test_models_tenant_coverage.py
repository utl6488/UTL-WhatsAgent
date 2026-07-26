"""Lint test: every model that carries a `company_id` column MUST inherit `TenantMixin`.

The `TenantSession` filter treats `issubclass(model, TenantMixin)` as the single source
of truth for row-level scoping. If a model declares `company_id` but forgets the mixin,
its rows are silently visible cross-tenant. This test walks every ORM class registered
on `Base.metadata` and fails closed on that mistake.
"""

from __future__ import annotations

# Importing the package registers every model on Base.metadata.
import utl_shared.models as _models  # noqa: F401
from utl_shared.models.base import Base, TenantMixin


def _iter_mapped_classes() -> list[type]:
    return [mapper.class_ for mapper in Base.registry.mappers]


def test_every_company_id_bearing_model_uses_tenant_mixin() -> None:
    """Any model with a NOT NULL `company_id` column must inherit `TenantMixin`.

    A nullable `company_id` column is an explicit opt-out (e.g. system-scoped rows
    like the `roles` table, where NULL means "shared across all tenants"); those are
    not caught by this lint on purpose.
    """

    offenders: list[str] = []
    for cls in _iter_mapped_classes():
        col = cls.__table__.columns.get("company_id")
        if col is None:
            continue
        if not col.nullable and not issubclass(cls, TenantMixin):
            offenders.append(cls.__name__)

    assert not offenders, (
        "The following models declare a NOT NULL `company_id` but do not inherit "
        f"`TenantMixin`, which would bypass TenantSession row-level filtering: {offenders}"
    )


def test_phase_2_expected_tenant_models_use_mixin() -> None:
    """Sanity check: the Phase-2 models we know must be tenant-scoped are actually tagged."""

    from utl_shared.models import AuditLog, User

    assert issubclass(User, TenantMixin)
    assert issubclass(AuditLog, TenantMixin)


def test_phase_2_shared_models_are_not_tenant_mixin() -> None:
    """Shared/global catalog rows must NOT carry TenantMixin — otherwise a NULL
    company_id would violate its NOT NULL constraint at write time."""

    from utl_shared.models import BillingPlan, Company, Permission, WebhookEvent

    assert not issubclass(Company, TenantMixin)
    assert not issubclass(BillingPlan, TenantMixin)
    assert not issubclass(Permission, TenantMixin)
    assert not issubclass(WebhookEvent, TenantMixin)
