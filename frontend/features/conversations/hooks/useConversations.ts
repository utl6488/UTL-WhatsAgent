"use client";

import { useQuery } from "@tanstack/react-query";
import { qk } from "@/lib/query/keys";
import { endpoints } from "@/lib/api/endpoints";
import { useCurrentTenant } from "@/features/auth/hooks/useCurrentTenant";
import type { Conversation, ConversationFilters } from "../types";

interface UseConversationsOptions {
  filters?: ConversationFilters;
}

export function useConversations({ filters }: UseConversationsOptions = {}) {
  const { currentCompanyId } = useCurrentTenant();

  return useQuery({
    queryKey: qk.conversations.list(currentCompanyId ?? "", filters as Record<string, unknown>),
    queryFn: async () => {
      const params: Record<string, string> = {};
      if (filters?.status && filters.status !== "all") {
        params.status = filters.status;
      }
      if (filters?.assignee) {
        params.assignee = filters.assignee;
      }
      if (filters?.search) {
        params.search = filters.search;
      }
      const data = await endpoints.conversations.list(params);
      return data as { conversations: Conversation[]; total: number };
    },
    enabled: !!currentCompanyId,
  });
}
