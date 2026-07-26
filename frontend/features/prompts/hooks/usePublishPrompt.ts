"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { qk } from "@/lib/query/keys";
import { endpoints } from "@/lib/api/endpoints";
import { useCurrentTenant } from "@/features/auth/hooks/useCurrentTenant";
import { toast } from "sonner";

interface PublishInput {
  promptId: string;
  versionId: string;
}

/**
 * Pessimistic publish — confirmation handled in UI (PublishDialog).
 * On success invalidates prompt detail + versions + list.
 */
export function usePublishPrompt() {
  const queryClient = useQueryClient();
  const { currentCompanyId } = useCurrentTenant();

  return useMutation({
    mutationFn: ({ promptId, versionId }: PublishInput) =>
      endpoints.prompts.publish(promptId, versionId),
    onSuccess: (_data, variables) => {
      queryClient.invalidateQueries({
        queryKey: qk.prompts.versions(variables.promptId),
      });
      queryClient.invalidateQueries({
        queryKey: qk.prompts.detail(variables.promptId),
      });
      queryClient.invalidateQueries({
        queryKey: qk.prompts.list(currentCompanyId ?? ""),
      });
      toast.success("Prompt version published successfully");
    },
    onError: (error: Error) => {
      toast.error(error.message || "Failed to publish prompt");
    },
  });
}
