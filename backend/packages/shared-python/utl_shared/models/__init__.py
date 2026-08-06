"""SQLAlchemy Base + mixins + Phase-2 ORM models.

Importing this package is what registers every model on `Base.metadata`. Alembic's
`env.py` imports `utl_shared.models` for that side-effect; new models added in later
phases must also be re-exported here so autogenerate sees them.
"""

from utl_shared.models.ai import (
    DEFAULT_PROMPT_NAME,
    DEFAULT_SYSTEM_MESSAGE,
    AiConfig,
    Prompt,
)
from utl_shared.models.audit import AuditLog
from utl_shared.models.base import (
    NAMING_CONVENTION,
    Base,
    SoftDeleteMixin,
    TenantMixin,
    TimestampMixin,
    metadata,
    uuid_pk,
)
from utl_shared.models.billing import (
    BillingPlan,
    Invoice,
    Subscription,
    UsageDailyRollup,
    UsageMonthlyRollup,
)
from utl_shared.models.company import Company
from utl_shared.models.conversation import Conversation, Message, MessageAttachment
from utl_shared.models.enums import (
    COMPANY_STATUS_ENUM,
    CONVERSATION_STATUS_ENUM,
    KB_DOCUMENT_STATUS_ENUM,
    KB_SOURCE_TYPE_ENUM,
    MESSAGE_CONTENT_TYPE_ENUM,
    MESSAGE_DIRECTION_ENUM,
    MESSAGE_SENDER_TYPE_ENUM,
    MESSAGE_STATUS_ENUM,
    USER_STATUS_ENUM,
    WEBHOOK_SOURCE_ENUM,
    WEBHOOK_STATUS_ENUM,
    WHATSAPP_CHANNEL_TYPE_ENUM,
    WHATSAPP_QR_SESSION_STATUS_ENUM,
    CompanyStatus,
    ConversationStatus,
    KbDocumentStatus,
    KbSourceType,
    MessageContentType,
    MessageDirection,
    MessageSenderType,
    MessageStatus,
    UserStatus,
    WebhookSource,
    WebhookStatus,
    WhatsAppChannelType,
    WhatsAppQrSessionStatus,
)
from utl_shared.models.invite import InviteToken
from utl_shared.models.kb import KbChunk, KbDocument
from utl_shared.models.llm_usage import LlmUsage
from utl_shared.models.notification import (
    NOTIFICATION_EVENT_TYPES,
    Notification,
    NotificationPreference,
)
from utl_shared.models.password_reset import PasswordResetToken
from utl_shared.models.rbac import Permission, Role, RolePermission, UserRole
from utl_shared.models.semantic_cache import SemanticCacheEntry
from utl_shared.models.usage_alert import UsageAlert
from utl_shared.models.user import RefreshToken, User
from utl_shared.models.webhook import WebhookEvent
from utl_shared.models.whatsapp import WhatsAppAccount
from utl_shared.models.whatsapp_qr import (
    WhatsAppQrCredentials,
    WhatsAppQrKey,
    WhatsAppQrSession,
)

__all__ = [
    "COMPANY_STATUS_ENUM",
    "CONVERSATION_STATUS_ENUM",
    "DEFAULT_PROMPT_NAME",
    "DEFAULT_SYSTEM_MESSAGE",
    "KB_DOCUMENT_STATUS_ENUM",
    "KB_SOURCE_TYPE_ENUM",
    "MESSAGE_CONTENT_TYPE_ENUM",
    "MESSAGE_DIRECTION_ENUM",
    "MESSAGE_SENDER_TYPE_ENUM",
    "MESSAGE_STATUS_ENUM",
    "NAMING_CONVENTION",
    "USER_STATUS_ENUM",
    "WEBHOOK_SOURCE_ENUM",
    "WEBHOOK_STATUS_ENUM",
    "WHATSAPP_CHANNEL_TYPE_ENUM",
    "WHATSAPP_QR_SESSION_STATUS_ENUM",
    "AiConfig",
    "AuditLog",
    "Base",
    "BillingPlan",
    "Company",
    "CompanyStatus",
    "Conversation",
    "ConversationStatus",
    "InviteToken",
    "Invoice",
    "KbChunk",
    "KbDocument",
    "KbDocumentStatus",
    "KbSourceType",
    "LlmUsage",
    "Message",
    "MessageAttachment",
    "MessageContentType",
    "MessageDirection",
    "MessageSenderType",
    "MessageStatus",
    "NOTIFICATION_EVENT_TYPES",
    "Notification",
    "NotificationPreference",
    "PasswordResetToken",
    "Permission",
    "Prompt",
    "RefreshToken",
    "Role",
    "RolePermission",
    "SemanticCacheEntry",
    "SoftDeleteMixin",
    "Subscription",
    "TenantMixin",
    "TimestampMixin",
    "UsageAlert",
    "UsageDailyRollup",
    "UsageMonthlyRollup",
    "User",
    "UserRole",
    "UserStatus",
    "WebhookEvent",
    "WebhookSource",
    "WebhookStatus",
    "WhatsAppAccount",
    "WhatsAppChannelType",
    "WhatsAppQrCredentials",
    "WhatsAppQrKey",
    "WhatsAppQrSession",
    "WhatsAppQrSessionStatus",
    "metadata",
    "uuid_pk",
]
