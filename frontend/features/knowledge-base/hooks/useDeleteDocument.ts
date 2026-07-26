"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { qk } from "@/lib/query/keys";
import { endpoints } from "@/lib/api/endpoints";
import { useCurrentTenant } from "@/features/auth/hooks/useCurrentTenant";
import { toast } from "sonner";

/**
 * Pessimistic delete — waits for server confirmation before removing from cache.
 * UI must show a typed confirmation dialog before calling mutate().
 */
export function useDeleteDocument() {
  const queryClient = useQueryClient();
  const { currentCompanyId } = useCurrentTenant();

  return useMutation({
    mutationFn: (documentId: string) =>
      endpoints.knowledgeBase.delete(documentId),
    onSuccess: () => {
      queryClient.invalidateQueries({
        queryKey: qk.kb.documents(currentCompanyId ?? ""),
      });
      toast.success("Document deleted successfully");
    },
    onError: (error: Error) => {
      toast.error(error.message || "Failed to delete document");
    },
  });
}
