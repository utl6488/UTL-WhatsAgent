"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { qk } from "@/lib/query/keys";
import { endpoints } from "@/lib/api/endpoints";
import { useHandoffStore } from "@/stores/handoff.store";
import { toast } from "sonner";

/**
 * Release a conversation back to AI.
 */
export function useReleaseHandoff() {
  const queryClient = useQueryClient();
  const cancelHandoff = useHandoffStore((s) => s.cancelHandoff);

  return useMutation({
    mutationFn: async (conversationId: string) => {
      return endpoints.conversations.release(conversationId);
    },
    onSuccess: (_data, conversationId) => {
      cancelHandoff();
      queryClient.invalidateQueries({
        queryKey: qk.conversations.detail(conversationId),
      });
      toast.success("Conversation released to AI");
    },
    onError: () => {
      toast.error("Failed to release conversation");
    },
  });
}
