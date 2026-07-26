"""/conversations read APIs.

Reply/handoff endpoints land in Phase 11; here we cover the read paths the operator
console needs to render the queue + message thread.
"""

from __future__ import annotations

import base64
import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from utl_shared.models import Conversation, Message
from utl_shared.models.enums import ConversationStatus

from app.api.v1.conversations.schemas import (
    ConversationListResponse,
    ConversationResponse,
    MessageListResponse,
    MessageResponse,
)
from app.deps.auth import AuthenticatedUser, get_current_user, require
from app.deps.db import get_tenant_session

router = APIRouter(prefix="/conversations", tags=["conversations"])


async def _load_conversation(
    session: AsyncSession, conversation_id: uuid.UUID, company_id: uuid.UUID
) -> Conversation:
    row = (
        await session.scalars(
            select(Conversation).where(
                Conversation.id == conversation_id,
                Conversation.company_id == company_id,
            )
        )
    ).one_or_none()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "error": {
                    "code": "conversation.not_found",
                    "message": "Conversation not found",
                }
            },
        )
    return row


def _encode_cursor(created_at: datetime, message_id: uuid.UUID) -> str:
    raw = f"{created_at.isoformat()}|{message_id}"
    return base64.urlsafe_b64encode(raw.encode("utf-8")).decode("ascii")


def _decode_cursor(cursor: str) -> tuple[datetime, uuid.UUID]:
    try:
        raw = base64.urlsafe_b64decode(cursor.encode("ascii")).decode("utf-8")
        created_str, uid = raw.split("|", 1)
        return datetime.fromisoformat(created_str), uuid.UUID(uid)
    except (ValueError, UnicodeDecodeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error": {"code": "conversation.cursor.invalid", "message": str(exc)}},
        ) from exc


@router.get(
    "",
    response_model=ConversationListResponse,
    dependencies=[Depends(require("conversation:read"))],
)
async def list_conversations(
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_tenant_session)],
    status_filter: Annotated[ConversationStatus | None, Query(alias="status")] = None,
    assigned_agent_id: uuid.UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> ConversationListResponse:
    stmt = select(Conversation).order_by(Conversation.last_message_at.desc().nulls_last())
    if status_filter is not None:
        stmt = stmt.where(Conversation.status == status_filter)
    if assigned_agent_id is not None:
        stmt = stmt.where(Conversation.assigned_agent_id == assigned_agent_id)
    stmt = stmt.limit(limit)

    rows = (await session.scalars(stmt)).all()
    return ConversationListResponse(items=[ConversationResponse.model_validate(r) for r in rows])


@router.get(
    "/{conversation_id}",
    response_model=ConversationResponse,
    dependencies=[Depends(require("conversation:read"))],
)
async def get_conversation(
    conversation_id: uuid.UUID,
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_tenant_session)],
) -> ConversationResponse:
    row = await _load_conversation(session, conversation_id, user.company_id)
    return ConversationResponse.model_validate(row)


@router.get(
    "/{conversation_id}/messages",
    response_model=MessageListResponse,
    dependencies=[Depends(require("conversation:read"))],
)
async def list_messages(
    conversation_id: uuid.UUID,
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_tenant_session)],
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> MessageListResponse:
    await _load_conversation(session, conversation_id, user.company_id)

    stmt = (
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.created_at.desc(), Message.id.desc())
    )
    if cursor is not None:
        after_created, after_id = _decode_cursor(cursor)
        stmt = stmt.where(
            (Message.created_at < after_created)
            | ((Message.created_at == after_created) & (Message.id < after_id))
        )
    stmt = stmt.limit(limit + 1)

    rows = (await session.scalars(stmt)).all()
    if len(rows) > limit:
        rows = rows[:limit]
        last = rows[-1]
        next_cursor: str | None = _encode_cursor(last.created_at, last.id)
    else:
        next_cursor = None

    return MessageListResponse(
        items=[MessageResponse.model_validate(r) for r in rows],
        next_cursor=next_cursor,
    )


__all__ = ["router"]
