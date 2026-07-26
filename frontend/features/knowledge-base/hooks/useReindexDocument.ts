"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { qk } from "@/lib/query/keys";
import { endpoints } from "@/lib/api/endpoints";
import { toast } from "sonner";

/**
 * Triggers reindexing of a document. Pessimistic — waits for confirmation.
 * Invalidates document detail and chunks on success.
 */
export function useReindexDocument(documentId: string) {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: () => endpoints.knowledgeBase.reindex(documentId),
    onSuccess: () => {
      queryClient.invalidateQueries({
        queryKey: qk.kb.chunks(documentId),
      });
      toast.success("Reindexing started");
    },
    onError: (error: Error) => {
      toast.error(error.message || "Failed to start reindexing");
    },
  });
}
