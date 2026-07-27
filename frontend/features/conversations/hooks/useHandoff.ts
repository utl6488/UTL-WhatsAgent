"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { qk } from "@/lib/query/keys";
import { endpoints } from "@/lib/api/endpoints";
import { useHandoffStore } from "@/stores/handoff.store";
import { toast } from "sonner";

/**
 * Take over a conversation from AI.
 */
export function useHandoff() {
  const queryClient = useQueryClient();
  const startHandoff = useHandoffStore((s) => s.startHandoff);

  return useMutation({
    mutationFn: async (conversationId: string) => {
      return endpoints.conversations.handoff(conversationId);
    },
    onSuccess: (_data, conversationId) => {
      startHandoff(conversationId);
      queryClient.invalidateQueries({
        queryKey: qk.conversations.detail(conversationId),
      });
      toast.success("You are now handling this conversation");
    },
    onError: () => {
      toast.error("Failed to take over conversation");
    },
  });
}
