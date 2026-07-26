"use client";

import { useQuery } from "@tanstack/react-query";
import { qk } from "@/lib/query/keys";
import { endpoints } from "@/lib/api/endpoints";
import type { PromptVersionsResponse } from "../types";

export function usePromptVersions(promptId: string) {
  return useQuery<PromptVersionsResponse>({
    queryKey: qk.prompts.versions(promptId),
    queryFn: () =>
      endpoints.prompts.versions(promptId) as Promise<PromptVersionsResponse>,
    enabled: !!promptId,
  });
}
