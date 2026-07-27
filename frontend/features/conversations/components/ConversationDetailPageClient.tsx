"use client";

import { useConversation } from "../hooks/useConversation";
import { useConversationSocket } from "../hooks/useConversationSocket";
import { useMarkRead } from "../hooks/useMarkRead";
import { useEffect } from "react";
import { Conversation } from "./Conversation";
import { LoadingState } from "@/components/feedback/LoadingState";
import { ErrorState } from "@/components/feedback/ErrorState";

interface ConversationDetailPageClientProps {
  conversationId: string;
}

export function ConversationDetailPageClient({
  conversationId,
}: ConversationDetailPageClientProps) {
  const { data, isLoading, error } = useConversation(conversationId);
  const markRead = useMarkRead();

  // Subscribe to socket events for this conversation
  useConversationSocket(conversationId);

  // Mark as read when opening
  useEffect(() => {
    if (conversationId) {
      markRead.mutate(conversationId);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [conversationId]);

  if (isLoading) {
    return <LoadingState message="Loading conversation..." />;
  }

  if (error || !data) {
    return (
      <ErrorState
        message="The conversation could not be loaded. Please try again."
      />
    );
  }

  return <Conversation conversation={data} />;
}
