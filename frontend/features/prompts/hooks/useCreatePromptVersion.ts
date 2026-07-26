"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { qk } from "@/lib/query/keys";
import { endpoints } from "@/lib/api/endpoints";
import { useCurrentTenant } from "@/features/auth/hooks/useCurrentTenant";
import { toast } from "sonner";

interface CreateVersionInput {
  promptId: string;
  content: string;
}

/**
 * Every save creates a new immutable version.
 * Pessimistic — waits for server confirmation.
 */
export function useCreatePromptVersion() {
  const queryClient = useQueryClient();
  const { currentCompanyId } = useCurrentTenant();

  return useMutation({
    mutationFn: ({ promptId, content }: CreateVersionInput) =>
      endpoints.prompts.update(promptId, { content }),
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
      toast.success("New version saved");
    },
    onError: (error: Error) => {
      toast.error(error.message || "Failed to save version");
    },
  });
}
