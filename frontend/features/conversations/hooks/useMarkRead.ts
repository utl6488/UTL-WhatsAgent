"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { qk } from "@/lib/query/keys";
import { endpoints } from "@/lib/api/endpoints";
import { useCurrentTenant } from "@/features/auth/hooks/useCurrentTenant";

/**
 * Mark a conversation as read.
 */
export function useMarkRead() {
  const queryClient = useQueryClient();
  const { currentCompanyId } = useCurrentTenant();

  return useMutation({
    mutationFn: async (conversationId: string) => {
      return endpoints.conversations.markRead(conversationId);
    },
    onSuccess: (_data, conversationId) => {
      // Update the conversation list to clear unread count
      queryClient.invalidateQueries({
        queryKey: qk.conversations.list(currentCompanyId ?? ""),
      });
      queryClient.invalidateQueries({
        queryKey: qk.conversations.detail(conversationId),
      });
    },
  });
}
