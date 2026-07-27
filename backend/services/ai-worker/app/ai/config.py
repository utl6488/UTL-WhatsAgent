"""AI config + prompt loaders.

Migration 0007 seeds a default row for every company that exists at deploy time. For
companies created after 0007 lands, we lazily upsert the same defaults on first use
so tenants provisioned mid-flight aren't stuck without a config.
"""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from utl_shared.models import DEFAULT_PROMPT_NAME, DEFAULT_SYSTEM_MESSAGE, AiConfig, Prompt


async def get_or_create_default_ai_config(session: AsyncSession, company_id: uuid.UUID) -> AiConfig:
    """Return the tenant's AiConfig row, creating defaults if missing."""

    existing = (
        await session.scalars(
            select(AiConfig)
            .where(AiConfig.company_id == company_id)
            .execution_options(skip_tenant_filter=True)
        )
    ).one_or_none()
    if existing is not None:
        return existing

    prompt = (
        await session.scalars(
            select(Prompt)
            .where(Prompt.company_id == company_id, Prompt.name == DEFAULT_PROMPT_NAME)
            .order_by(Prompt.version.desc())
            .execution_options(skip_tenant_filter=True)
        )
    ).first()
    if prompt is None:
        prompt = Prompt(
            company_id=company_id,
            name=DEFAULT_PROMPT_NAME,
            version=1,
            system_message=DEFAULT_SYSTEM_MESSAGE,
        )
        session.add(prompt)
        await session.flush()

    config = AiConfig(company_id=company_id, active_prompt_id=prompt.id)
    session.add(config)
    await session.flush()
    return config


async def load_active_prompt(session: AsyncSession, config: AiConfig) -> Prompt:
    """Load the AiConfig's active prompt, falling back to the tenant's default."""

    if config.active_prompt_id is not None:
        prompt = (
            await session.scalars(
                select(Prompt)
                .where(Prompt.id == config.active_prompt_id)
                .execution_options(skip_tenant_filter=True)
            )
        ).one_or_none()
        if prompt is not None:
            return prompt

    prompt = (
        await session.scalars(
            select(Prompt)
            .where(Prompt.company_id == config.company_id, Prompt.name == DEFAULT_PROMPT_NAME)
            .order_by(Prompt.version.desc())
            .execution_options(skip_tenant_filter=True)
        )
    ).first()
    if prompt is not None:
        return prompt

    prompt = Prompt(
        company_id=config.company_id,
        name=DEFAULT_PROMPT_NAME,
        version=1,
        system_message=DEFAULT_SYSTEM_MESSAGE,
    )
    session.add(prompt)
    await session.flush()
    return prompt


__all__ = ["get_or_create_default_ai_config", "load_active_prompt"]
