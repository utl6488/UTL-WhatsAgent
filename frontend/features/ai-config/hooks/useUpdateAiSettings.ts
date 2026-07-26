"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { qk } from "@/lib/query/keys";
import { endpoints } from "@/lib/api/endpoints";
import { useCurrentTenant } from "@/features/auth/hooks/useCurrentTenant";
import { toast } from "sonner";
import type { AiSettings } from "../types";

/**
 * Pessimistic update — waits for server confirmation.
 * Config changes are not optimistically applied.
 */
export function useUpdateAiSettings() {
  const queryClient = useQueryClient();
  const { currentCompanyId } = useCurrentTenant();

  return useMutation({
    mutationFn: (data: Partial<AiSettings>) =>
      endpoints.aiSettings.update(data),
    onSuccess: () => {
      queryClient.invalidateQueries({
        queryKey: qk.ai.settings(currentCompanyId ?? ""),
      });
      toast.success("AI settings updated successfully");
    },
    onError: (error: Error) => {
      toast.error(error.message || "Failed to update AI settings");
    },
  });
}
