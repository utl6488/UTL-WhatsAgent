// ---------------------------------------------------------------------------
// Socket.IO event catalog — event names + payload types
// ---------------------------------------------------------------------------

// Server → Client events
export const SOCKET_EVENTS = {
  MESSAGE_NEW: "message:new",
  MESSAGE_STATUS: "message:status",
  CONVERSATION_UPDATED: "conversation:updated",
  CONVERSATION_HANDOFF: "conversation:handoff",
  NOTIFICATION_NEW: "notification:new",
  PRESENCE_AGENT: "presence:agent",
  USAGE_TICK: "usage:tick",
} as const;

// Client → Server events
export const SOCKET_EMIT = {
  CONVERSATION_SUBSCRIBE: "conversation:subscribe",
  CONVERSATION_UNSUBSCRIBE: "conversation:unsubscribe",
  TYPING: "typing",
} as const;

// ---------------------------------------------------------------------------
// Payload types — Server → Client
// ---------------------------------------------------------------------------

export type MessageStatus = "pending" | "sent" | "delivered" | "read" | "failed";

export interface MessagePayload {
  id: string;
  conversationId: string;
  content: string;
  sender: "customer" | "agent" | "ai";
  senderName?: string;
  clientMessageId?: string;
  timestamp: string;
  status: MessageStatus;
}

export interface MessageNewPayload {
  conversationId: string;
  message: MessagePayload;
}

export interface MessageStatusPayload {
  messageId: string;
  clientMessageId?: string;
  status: MessageStatus;
  conversationId: string;
}

export interface ConversationUpdatedPayload {
  conversation: {
    id: string;
    customerName: string;
    customerPhone: string;
    status: "open" | "closed";
    handler: "ai" | "agent";
    assignedAgentId?: string;
    assignedAgentName?: string;
    lastMessage?: string;
    lastMessageAt?: string;
    unreadCount: number;
  };
}

export interface ConversationHandoffPayload {
  conversationId: string;
  agentId: string | null;
  agentName?: string;
  mode: "agent" | "ai";
}

export interface NotificationNewPayload {
  notification: {
    id: string;
    type: string;
    title: string;
    body: string;
    createdAt: string;
    read: boolean;
  };
}

export interface PresenceAgentPayload {
  userId: string;
  online: boolean;
}

export interface UsageTickPayload {
  tokens: number;
  cost: number;
}

// ---------------------------------------------------------------------------
// Payload types — Client → Server
// ---------------------------------------------------------------------------

export interface ConversationSubscribePayload {
  conversationId: string;
}

export interface ConversationUnsubscribePayload {
  conversationId: string;
}

export interface TypingPayload {
  conversationId: string;
}

// ---------------------------------------------------------------------------
// Event map interfaces for typed socket usage
// ---------------------------------------------------------------------------

export interface ServerToClientEvents {
  [SOCKET_EVENTS.MESSAGE_NEW]: (payload: MessageNewPayload) => void;
  [SOCKET_EVENTS.MESSAGE_STATUS]: (payload: MessageStatusPayload) => void;
  [SOCKET_EVENTS.CONVERSATION_UPDATED]: (payload: ConversationUpdatedPayload) => void;
  [SOCKET_EVENTS.CONVERSATION_HANDOFF]: (payload: ConversationHandoffPayload) => void;
  [SOCKET_EVENTS.NOTIFICATION_NEW]: (payload: NotificationNewPayload) => void;
  [SOCKET_EVENTS.PRESENCE_AGENT]: (payload: PresenceAgentPayload) => void;
  [SOCKET_EVENTS.USAGE_TICK]: (payload: UsageTickPayload) => void;
}

export interface ClientToServerEvents {
  [SOCKET_EMIT.CONVERSATION_SUBSCRIBE]: (payload: ConversationSubscribePayload) => void;
  [SOCKET_EMIT.CONVERSATION_UNSUBSCRIBE]: (payload: ConversationUnsubscribePayload) => void;
  [SOCKET_EMIT.TYPING]: (payload: TypingPayload) => void;
}
