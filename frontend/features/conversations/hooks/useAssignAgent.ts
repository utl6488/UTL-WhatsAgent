"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { qk } from "@/lib/query/keys";
import { endpoints } from "@/lib/api/endpoints";
import { toast } from "sonner";

/**
 * Assign a conversation to a specific agent.
 */
export function useAssignAgent() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async ({
      conversationId,
      agentId,
    }: {
      conversationId: string;
      agentId: string;
    }) => {
      return endpoints.conversations.assign(conversationId, { agentId });
    },
    onSuccess: (_data, { conversationId }) => {
      queryClient.invalidateQueries({
        queryKey: qk.conversations.detail(conversationId),
      });
      queryClient.invalidateQueries({
        queryKey: qk.conversations.all,
      });
      toast.success("Conversation assigned");
    },
    onError: () => {
      toast.error("Failed to assign conversation");
    },
  });
}
