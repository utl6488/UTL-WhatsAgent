"use client";

import { useQuery } from "@tanstack/react-query";
import { qk } from "@/lib/query/keys";
import { endpoints } from "@/lib/api/endpoints";
import type { PromptDetailResponse } from "../types";

export function usePrompt(promptId: string) {
  return useQuery<PromptDetailResponse>({
    queryKey: qk.prompts.detail(promptId),
    queryFn: () => endpoints.prompts.detail(promptId) as Promise<PromptDetailResponse>,
    enabled: !!promptId,
  });
}
