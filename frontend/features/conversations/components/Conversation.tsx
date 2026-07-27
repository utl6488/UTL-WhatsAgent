"use client";

import type { ConversationDetail } from "../types";
import { ConversationHeader } from "./ConversationHeader";
import { MessageList } from "./MessageList";
import { HandoffBanner } from "./HandoffBanner";
import { Composer } from "./Composer";

interface ConversationProps {
  conversation: ConversationDetail;
}

/**
 * Compound component container for a full conversation view.
 */
export function Conversation({ conversation }: ConversationProps) {
  return (
    <div className="flex h-full flex-col">
      <ConversationHeader conversation={conversation} />
      <HandoffBanner conversation={conversation} />
      <div className="min-h-0 flex-1">
        <MessageList conversationId={conversation.id} />
      </div>
      <Composer conversation={conversation} />
    </div>
  );
}
