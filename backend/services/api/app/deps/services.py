"""Service-layer dependency providers (stateless service instances + sessions).

Auth-scoped deps (current-user, tenant session) live in `app.deps.auth` and
`app.deps.db` respectively to avoid an import cycle with the JWT layer.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from functools import lru_cache

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from utl_shared.rag import (
    EmbeddingClient,
    FakeEmbeddingClient,
    FakeQdrantClient,
    QdrantWrapper,
)

from app.core.settings import ApiSettings, get_settings
from app.db.engine import get_session_factory
from app.email.sender import EmailSender, build_email_sender
from app.handoff import AgentOutboundPublisher, InMemoryAgentOutbound
from app.handoff.presence_store import InMemoryPresenceStore, PresenceStore
from app.kb.object_store import InMemoryObjectStore, ObjectStore, S3ObjectStore
from app.kb.publisher import InMemoryKbIngestPublisher, KbIngestPublisher
from app.kb.service import KbIngestService
from app.security.jwt import JWTService
from app.security.password import PasswordHasher
from app.security.tokens import TokenCipher
from app.services.auth_service import AuthService
from app.services.invite_service import InviteService
from app.services.password_reset_service import PasswordResetService
from app.services.refresh_token_service import RefreshTokenService
from app.services.registration_service import RegistrationService
from app.services.semantic_cache_invalidator import SemanticCacheInvalidator


@lru_cache(maxsize=1)
def get_password_hasher() -> PasswordHasher:
    settings = get_settings()
    return PasswordHasher(
        time_cost=settings.password_hash_time_cost,
        memory_cost=settings.password_hash_memory_cost,
        parallelism=settings.password_hash_parallelism,
    )


@lru_cache(maxsize=1)
def get_jwt_service() -> JWTService:
    settings: ApiSettings = get_settings()
    return JWTService(
        secret=settings.jwt_secret.get_secret_value(),
        algorithm=settings.jwt_algorithm,
        issuer=settings.jwt_issuer,
        access_ttl_seconds=settings.jwt_access_ttl_seconds,
    )


@lru_cache(maxsize=1)
def get_refresh_token_service() -> RefreshTokenService:
    settings = get_settings()
    return RefreshTokenService(
        hasher=get_password_hasher(),
        refresh_ttl_seconds=settings.jwt_refresh_ttl_seconds,
    )


@lru_cache(maxsize=1)
def get_auth_service() -> AuthService:
    return AuthService(
        hasher=get_password_hasher(),
        jwt_service=get_jwt_service(),
        refresh_service=get_refresh_token_service(),
    )


@lru_cache(maxsize=1)
def get_invite_service() -> InviteService:
    settings = get_settings()
    return InviteService(
        hasher=get_password_hasher(),
        ttl_seconds=settings.invite_token_ttl_hours * 3600,
    )


@lru_cache(maxsize=1)
def get_password_reset_service() -> PasswordResetService:
    settings = get_settings()
    return PasswordResetService(
        hasher=get_password_hasher(),
        ttl_seconds=settings.password_reset_token_ttl_hours * 3600,
    )


@lru_cache(maxsize=1)
def get_token_cipher() -> TokenCipher:
    settings = get_settings()
    return TokenCipher(kek=settings.token_encryption_key.get_secret_value())


@lru_cache(maxsize=1)
def get_registration_service() -> RegistrationService:
    return RegistrationService(hasher=get_password_hasher())


@lru_cache(maxsize=1)
def get_email_sender() -> EmailSender:
    settings = get_settings()
    return build_email_sender(smtp_url=settings.smtp_url, from_addr=settings.smtp_from)


@lru_cache(maxsize=1)
def get_object_store() -> ObjectStore:
    """S3-compatible store in real deploys, in-memory fallback for local + tests.

    The API test fixtures override this to inject `InMemoryObjectStore`.
    """

    settings = get_settings()
    if settings.shared.app_env.value == "test":
        return InMemoryObjectStore()
    return S3ObjectStore(
        bucket=settings.object_store.bucket,
        endpoint_url=settings.object_store.endpoint,
        access_key=settings.object_store.access_key.get_secret_value(),
        secret_key=settings.object_store.secret_key.get_secret_value(),
        region=settings.object_store.region,
    )


@lru_cache(maxsize=1)
def get_kb_publisher() -> KbIngestPublisher:
    """Publisher default: in-memory. The real AMQP wrapper is wired at app boot from
    `main.py` (Phase 8+ owns the durable channel lifecycle)."""

    return InMemoryKbIngestPublisher()


@lru_cache(maxsize=1)
def get_embedding_client() -> EmbeddingClient:
    """Search-side embedder. Fake by default; production overrides at boot."""

    settings = get_settings()
    return FakeEmbeddingClient(dim=settings.embedding_dims)


@lru_cache(maxsize=1)
def get_kb_service() -> KbIngestService:
    return KbIngestService(object_store=get_object_store(), publisher=get_kb_publisher())


@lru_cache(maxsize=1)
def get_agent_outbound_publisher() -> AgentOutboundPublisher:
    """Agent-reply publisher. In-memory in dev/tests; production wires an AMQP channel."""

    return InMemoryAgentOutbound()


@lru_cache(maxsize=1)
def get_presence_store() -> PresenceStore:
    """Agent presence tracker. In-memory in dev/tests; Redis-backed in prod."""

    return InMemoryPresenceStore()


@lru_cache(maxsize=1)
def get_semantic_cache_invalidator() -> SemanticCacheInvalidator:
    """No Redis/Qdrant wiring yet at the api layer — invalidator falls back to the
    Postgres-only path, which is enough to satisfy the Phase 10 exit criteria (the
    worker's own lookups miss on a deleted row, so the reply is regenerated)."""

    return SemanticCacheInvalidator()


@lru_cache(maxsize=1)
def get_qdrant_wrapper() -> QdrantWrapper:
    """Qdrant client. Fake by default so the API test suite has no docker dependency.

    Production wires this to `qdrant_client.AsyncQdrantClient(url=..., api_key=...)`
    at boot (see `app.main` when the Phase-13 obs wiring lands — for now the fake is
    good enough because Phase 7 search is a debug endpoint).
    """

    settings = get_settings()
    return QdrantWrapper(FakeQdrantClient(), vector_size=settings.embedding_dims)


async def get_system_session() -> AsyncIterator[AsyncSession]:
    """Unscoped session — used by auth (login/register must read across tenants by email)."""

    factory: async_sessionmaker[AsyncSession] = get_session_factory()
    session = factory()
    try:
        yield session
        await session.commit()
    except Exception:
        await session.rollback()
        raise
    finally:
        await session.close()


__all__ = [
    "get_agent_outbound_publisher",
    "get_auth_service",
    "get_email_sender",
    "get_embedding_client",
    "get_invite_service",
    "get_jwt_service",
    "get_kb_publisher",
    "get_kb_service",
    "get_object_store",
    "get_password_hasher",
    "get_password_reset_service",
    "get_presence_store",
    "get_qdrant_wrapper",
    "get_refresh_token_service",
    "get_registration_service",
    "get_semantic_cache_invalidator",
    "get_system_session",
    "get_token_cipher",
]
