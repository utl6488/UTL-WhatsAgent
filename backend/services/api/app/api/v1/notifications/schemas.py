"""Request/response DTOs for /notifications."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

NotificationType = Literal[
    "new_message",
    "handoff",
    "user_invited",
    "kb_indexed",
    "prompt_published",
    "usage_alert",
    "system",
]


class NotificationDTO(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: uuid.UUID
    type: NotificationType
    title: str
    body: str
    created_at: datetime = Field(serialization_alias="createdAt")
    read: bool


class NotificationsListResponse(BaseModel):
    notifications: list[NotificationDTO]
    total: int
    unread_count: int = Field(serialization_alias="unreadCount")


class NotificationPreferenceDTO(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    event_type: NotificationType = Field(alias="eventType")
    in_app: bool = Field(alias="inApp")
    email: bool


class NotificationPreferencesResponse(BaseModel):
    preferences: list[NotificationPreferenceDTO]


class NotificationPreferencesUpdate(BaseModel):
    preferences: list[NotificationPreferenceDTO]


__all__ = [
    "NotificationDTO",
    "NotificationPreferenceDTO",
    "NotificationPreferencesResponse",
    "NotificationPreferencesUpdate",
    "NotificationType",
    "NotificationsListResponse",
]
