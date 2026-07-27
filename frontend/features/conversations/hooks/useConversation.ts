"use client";

import { useQuery } from "@tanstack/react-query";
import { qk } from "@/lib/query/keys";
import { endpoints } from "@/lib/api/endpoints";
import type { ConversationDetail } from "../types";

export function useConversation(conversationId: string) {
  return useQuery({
    queryKey: qk.conversations.detail(conversationId),
    queryFn: async () => {
      const data = await endpoints.conversations.detail(conversationId);
      return data as ConversationDetail;
    },
    enabled: !!conversationId,
  });
}
