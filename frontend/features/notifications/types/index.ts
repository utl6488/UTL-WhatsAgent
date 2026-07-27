// ---------------------------------------------------------------------------
// Notification domain types
// ---------------------------------------------------------------------------

export interface Notification {
  id: string;
  type: NotificationType;
  title: string;
  body: string;
  createdAt: string;
  read: boolean;
}

export type NotificationType =
  | "new_message"
  | "handoff"
  | "user_invited"
  | "kb_indexed"
  | "prompt_published"
  | "usage_alert"
  | "system";

export interface NotificationPreference {
  eventType: NotificationType;
  inApp: boolean;
  email: boolean;
}

export interface NotificationPreferencesResponse {
  preferences: NotificationPreference[];
}

export interface NotificationsListResponse {
  notifications: Notification[];
  total: number;
  unreadCount: number;
}
