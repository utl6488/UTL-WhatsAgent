"""/conversations read APIs.

Reply/handoff endpoints land in Phase 11; here we cover the read paths the operator
console needs to render the queue + message thread. Phase 8 also mounts a minimal
SSE stub (`GET /conversations/{id}/stream`) that emits assistant-reply events fanned
out from the AI worker.
"""

from __future__ import annotations

import asyncio
import base64
import contextlib
import uuid
from collections.abc import AsyncIterator, Callable
from datetime import UTC, datetime
from typing import Annotated, Any

import orjson
from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    Request,
    WebSocket,
    WebSocketDisconnect,
    status,
)
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from utl_shared.messaging import ConversationEvent, InMemoryReplyBus, ReplyBus
from utl_shared.models import Conversation, Message
from utl_shared.models.enums import (
    ConversationStatus,
    MessageContentType,
    MessageDirection,
    MessageSenderType,
    MessageStatus,
)

from app.api.v1.conversations.schemas import (
    AgentReplyRequest,
    ConversationListResponse,
    ConversationResponse,
    HandoffRequest,
    MessageListResponse,
    MessageResponse,
    PresenceHeartbeatResponse,
    ReleaseRequest,
)
from app.deps.auth import AuthenticatedUser, get_current_user, require
from app.deps.db import get_tenant_session
from app.deps.services import get_agent_outbound_publisher, get_presence_store
from app.handoff import AgentOutboundPublisher, PresenceStore
from app.handoff.outbound import AgentOutboundMessage
from app.realtime import get_reply_bus
from app.services.audit import record_audit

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


# ---- Agent handoff / reply endpoints ------------------------------------


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.post(
    "/{conversation_id}/messages",
    response_model=MessageResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require("conversation:reply"))],
)
async def post_agent_message(
    conversation_id: uuid.UUID,
    payload: AgentReplyRequest,
    request: Request,
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_tenant_session)],
    publisher: Annotated[AgentOutboundPublisher, Depends(get_agent_outbound_publisher)],
) -> MessageResponse:
    """Human agent posts a reply. Persists as `sender_type=agent`, publishes outbound,
    fans out an `agent_reply` event so other subscribers see it instantly."""

    text = payload.text.strip()
    if not text:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error": {"code": "conversation.reply.empty", "message": "text is required"}},
        )

    conv = await _load_conversation(session, conversation_id, user.company_id)

    now = datetime.now(UTC)
    correlation_id = payload.correlation_id or uuid.uuid4().hex
    pending_wamid = f"pending:{uuid.uuid4().hex}"
    message = Message(
        company_id=user.company_id,
        conversation_id=conv.id,
        wamid=pending_wamid,
        direction=MessageDirection.OUTBOUND,
        sender_type=MessageSenderType.AGENT,
        content_type=MessageContentType.TEXT,
        text=text,
        payload={
            "agent_user_id": str(user.user_id),
            "correlation_id": correlation_id,
        },
        status=MessageStatus.QUEUED,
    )
    session.add(message)
    await session.flush()

    conv.last_message_at = now
    if conv.status not in {ConversationStatus.HUMAN, ConversationStatus.CLOSED}:
        conv.status = ConversationStatus.HUMAN
    if conv.assigned_agent_id is None:
        conv.assigned_agent_id = user.user_id

    await publisher.publish(
        AgentOutboundMessage(
            company_id=user.company_id,
            whatsapp_account_id=conv.whatsapp_account_id,
            conversation_id=conv.id,
            message_id=message.id,
            to_wa_id=conv.contact_wa_id,
            text=text,
            correlation_id=correlation_id,
        )
    )

    await get_reply_bus().publish(
        ConversationEvent(
            company_id=user.company_id,
            conversation_id=conv.id,
            type="agent_reply",
            message_id=message.id,
            text=text,
            sender_type="agent",
            status=conv.status.value,
            payload={"agent_user_id": str(user.user_id)},
            created_at=now,
        )
    )

    record_audit(
        session,
        company_id=user.company_id,
        actor_user_id=user.user_id,
        action="conversation.agent_reply",
        resource_type="conversation",
        resource_id=str(conv.id),
        details={"message_id": str(message.id), "correlation_id": correlation_id},
        ip=_client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )

    await session.refresh(message, attribute_names=["created_at"])
    return MessageResponse.model_validate(message)


@router.post(
    "/{conversation_id}/handoff",
    response_model=ConversationResponse,
    dependencies=[Depends(require("conversation:handoff"))],
)
async def force_handoff(
    conversation_id: uuid.UUID,
    payload: HandoffRequest,
    request: Request,
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_tenant_session)],
) -> ConversationResponse:
    """Manually flip a conversation to `handoff_pending` (or `human` if agent is set)."""

    conv = await _load_conversation(session, conversation_id, user.company_id)

    if payload.assigned_agent_id is not None:
        conv.assigned_agent_id = payload.assigned_agent_id
        conv.status = ConversationStatus.HUMAN
    else:
        conv.status = ConversationStatus.HANDOFF_PENDING

    await get_reply_bus().publish(
        ConversationEvent(
            company_id=user.company_id,
            conversation_id=conv.id,
            type="handoff",
            sender_type="system",
            assigned_agent_id=conv.assigned_agent_id,
            status=conv.status.value,
            payload={"reason": payload.reason or "manual"},
        )
    )

    record_audit(
        session,
        company_id=user.company_id,
        actor_user_id=user.user_id,
        action="conversation.handoff",
        resource_type="conversation",
        resource_id=str(conv.id),
        details={
            "reason": payload.reason,
            "assigned_agent_id": (
                str(payload.assigned_agent_id) if payload.assigned_agent_id else None
            ),
        },
        ip=_client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )

    await session.refresh(conv, attribute_names=["created_at", "updated_at"])
    return ConversationResponse.model_validate(conv)


@router.post(
    "/{conversation_id}/release",
    response_model=ConversationResponse,
    dependencies=[Depends(require("conversation:handoff"))],
)
async def release_conversation(
    conversation_id: uuid.UUID,
    payload: ReleaseRequest,
    request: Request,
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_tenant_session)],
) -> ConversationResponse:
    """Return-to-bot (or close). Clears `assigned_agent_id`, flips status."""

    conv = await _load_conversation(session, conversation_id, user.company_id)
    prior_status = conv.status.value

    conv.status = ConversationStatus.CLOSED if payload.close else ConversationStatus.BOT
    conv.assigned_agent_id = None

    await get_reply_bus().publish(
        ConversationEvent(
            company_id=user.company_id,
            conversation_id=conv.id,
            type="status_change",
            sender_type="system",
            status=conv.status.value,
            payload={"prior_status": prior_status, "reason": payload.reason or "release"},
        )
    )

    record_audit(
        session,
        company_id=user.company_id,
        actor_user_id=user.user_id,
        action="conversation.release",
        resource_type="conversation",
        resource_id=str(conv.id),
        details={"prior_status": prior_status, "close": payload.close, "reason": payload.reason},
        ip=_client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )

    await session.refresh(conv, attribute_names=["created_at", "updated_at"])
    return ConversationResponse.model_validate(conv)


@router.post(
    "/agent/presence",
    response_model=PresenceHeartbeatResponse,
    dependencies=[Depends(require("conversation:reply"))],
)
async def heartbeat_presence(
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    presence: Annotated[PresenceStore, Depends(get_presence_store)],
) -> PresenceHeartbeatResponse:
    """Agent heartbeat. UI calls this every ~30s so the presence set stays fresh."""

    await presence.heartbeat(user.company_id, user.user_id)
    return PresenceHeartbeatResponse(
        agent_id=user.user_id,
        company_id=user.company_id,
        at=datetime.now(UTC),
    )


# ---- Realtime pub/sub (SSE + WS) -----------------------------------------


def _event_payload(event: ConversationEvent) -> dict[str, Any]:
    return {
        "type": event.type,
        "message_id": str(event.message_id) if event.message_id else None,
        "conversation_id": str(event.conversation_id),
        "text": event.text,
        "sender_type": event.sender_type,
        "assigned_agent_id": (str(event.assigned_agent_id) if event.assigned_agent_id else None),
        "status": event.status,
        "confidence_score": event.confidence_score,
        "payload": event.payload,
        "created_at": event.created_at.isoformat(),
    }


async def _subscribe(
    bus: ReplyBus,
    company_id: uuid.UUID,
    conversation_id: uuid.UUID,
) -> tuple[asyncio.Queue[ConversationEvent], Callable[[], None]]:
    """Return a queue that receives events for `conversation_id` + an unsubscribe fn."""

    queue: asyncio.Queue[ConversationEvent] = asyncio.Queue(maxsize=64)

    async def _forward(event: ConversationEvent) -> None:
        if event.conversation_id != conversation_id:
            return
        try:
            queue.put_nowait(event)
        except asyncio.QueueFull:
            with contextlib.suppress(asyncio.QueueEmpty):
                queue.get_nowait()
            queue.put_nowait(event)

    if isinstance(bus, InMemoryReplyBus):
        unsub = bus.subscribe(company_id, _forward)
        return queue, unsub

    stop = asyncio.Event()

    async def _pump() -> None:
        async for raw in bus.subscribe(company_id, stop=stop):  # type: ignore[attr-defined]
            if str(raw.get("conversation_id")) != str(conversation_id):
                continue
            event = ConversationEvent(
                company_id=uuid.UUID(str(raw["company_id"])),
                conversation_id=uuid.UUID(str(raw["conversation_id"])),
                type=str(raw.get("type", "reply")),
                message_id=(uuid.UUID(str(raw["message_id"])) if raw.get("message_id") else None),
                text=raw.get("text"),
                sender_type=str(raw.get("sender_type", "bot")),
                assigned_agent_id=(
                    uuid.UUID(str(raw["assigned_agent_id"]))
                    if raw.get("assigned_agent_id")
                    else None
                ),
                status=raw.get("status"),
                confidence_score=raw.get("confidence_score"),
                payload=raw.get("payload") or {},
            )
            await _forward(event)

    pump_task = asyncio.create_task(_pump())

    def _unsub() -> None:
        stop.set()
        pump_task.cancel()

    return queue, _unsub


async def _sse_iterator(
    request: Request,
    bus: ReplyBus,
    company_id: uuid.UUID,
    conversation_id: uuid.UUID,
) -> AsyncIterator[bytes]:
    """Emit SSE frames for conversation events scoped to a single conversation.

    Phase-11 events carry a `type` (reply / handoff / status_change / agent_reply)
    which the SSE `event:` line surfaces so front-end code can multiplex handlers.
    """

    queue, unsubscribe = await _subscribe(bus, company_id, conversation_id)
    try:
        yield b": stream opened\n\n"
        while True:
            if await request.is_disconnected():
                return
            try:
                event = await asyncio.wait_for(queue.get(), timeout=15.0)
            except TimeoutError:
                yield b": keepalive\n\n"
                continue
            payload = orjson.dumps(_event_payload(event))
            yield (b"event: " + event.type.encode("utf-8") + b"\ndata: " + payload + b"\n\n")
    finally:
        unsubscribe()


@router.get(
    "/{conversation_id}/stream",
    dependencies=[Depends(require("conversation:read"))],
)
async def stream_conversation(
    conversation_id: uuid.UUID,
    request: Request,
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_tenant_session)],
) -> StreamingResponse:
    await _load_conversation(session, conversation_id, user.company_id)
    bus = get_reply_bus()
    return StreamingResponse(
        _sse_iterator(request, bus, user.company_id, conversation_id),
        media_type="text/event-stream",
        headers={"cache-control": "no-cache", "x-accel-buffering": "no"},
    )


@router.websocket("/{conversation_id}/ws")
async def stream_conversation_ws(
    websocket: WebSocket,
    conversation_id: uuid.UUID,
) -> None:
    """WebSocket alternative to the SSE stream.

    Authentication is via `?token=` query param (bearer JWT). Same permission gate as
    the SSE endpoint (`conversation:read`). Emits a JSON frame per event with the
    same shape as the SSE payload.
    """

    from app.deps.services import get_jwt_service

    token = websocket.query_params.get("token")
    if not token:
        await websocket.close(code=4401)
        return
    try:
        claims = get_jwt_service().verify_access_token(token)
    except Exception:
        await websocket.close(code=4401)
        return

    # Minimal RBAC: JWT payload carries `perms`; ensure conversation:read is set.
    if not claims.has_perm("conversation:read"):
        await websocket.close(code=4403)
        return

    await websocket.accept()
    company_id = claims.company_id
    bus = get_reply_bus()
    queue, unsubscribe = await _subscribe(bus, company_id, conversation_id)
    try:
        while True:
            try:
                event = await asyncio.wait_for(queue.get(), timeout=15.0)
            except TimeoutError:
                await websocket.send_json({"type": "keepalive"})
                continue
            await websocket.send_json(_event_payload(event))
    except WebSocketDisconnect:
        return
    finally:
        unsubscribe()


__all__ = ["router"]
