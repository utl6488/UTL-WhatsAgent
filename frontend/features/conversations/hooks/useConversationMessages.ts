"use client";

import { useQuery } from "@tanstack/react-query";
import { qk } from "@/lib/query/keys";
import { endpoints } from "@/lib/api/endpoints";
import type { Message } from "../types";

export function useConversationMessages(conversationId: string) {
  return useQuery({
    queryKey: qk.conversations.messages(conversationId),
    queryFn: async () => {
      const data = await endpoints.conversations.messages(conversationId);
      return data as { messages: Message[] };
    },
    enabled: !!conversationId,
  });
}
