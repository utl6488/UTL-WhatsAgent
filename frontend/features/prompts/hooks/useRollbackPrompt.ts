"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { qk } from "@/lib/query/keys";
import { endpoints } from "@/lib/api/endpoints";
import { useCurrentTenant } from "@/features/auth/hooks/useCurrentTenant";
import { toast } from "sonner";

interface RollbackInput {
  promptId: string;
  /** The content from the older version to copy into a NEW version */
  content: string;
}

/**
 * Rollback creates a NEW version copying an older one — never mutates history.
 * This is semantically a "create version with old content" operation.
 */
export function useRollbackPrompt() {
  const queryClient = useQueryClient();
  const { currentCompanyId } = useCurrentTenant();

  return useMutation({
    mutationFn: ({ promptId, content }: RollbackInput) =>
      endpoints.prompts.update(promptId, { content, isRollback: true }),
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
      toast.success("Rolled back — new version created from older content");
    },
    onError: (error: Error) => {
      toast.error(error.message || "Failed to rollback prompt");
    },
  });
}
