// ---------------------------------------------------------------------------
// Conversation domain types
// ---------------------------------------------------------------------------

export type ConversationStatus = "open" | "closed";
export type ConversationHandler = "ai" | "agent";
export type MessageSender = "customer" | "agent" | "ai";
export type MessageStatus = "pending" | "sent" | "delivered" | "read" | "failed";

export interface Conversation {
  id: string;
  customerName: string;
  customerPhone: string;
  status: ConversationStatus;
  handler: ConversationHandler;
  assignedAgentId?: string;
  assignedAgentName?: string;
  lastMessage?: string;
  lastMessageAt?: string;
  unreadCount: number;
  createdAt: string;
  updatedAt: string;
}

export interface Message {
  id: string;
  conversationId: string;
  content: string;
  sender: MessageSender;
  senderName?: string;
  clientMessageId?: string;
  timestamp: string;
  status: MessageStatus;
}

export interface ConversationDetail extends Conversation {
  customer: {
    id: string;
    name: string;
    phone: string;
    email?: string;
    totalConversations: number;
    firstContactAt: string;
  };
}

export interface ConversationFilters {
  status?: ConversationStatus | "all";
  assignee?: string;
  search?: string;
}

export interface Agent {
  id: string;
  name: string;
  email: string;
  online?: boolean;
}
