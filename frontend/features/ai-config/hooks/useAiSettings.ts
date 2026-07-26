"use client";

import { useQuery } from "@tanstack/react-query";
import { qk } from "@/lib/query/keys";
import { endpoints } from "@/lib/api/endpoints";
import { useCurrentTenant } from "@/features/auth/hooks/useCurrentTenant";
import type { AiSettingsResponse } from "../types";

export function useAiSettings() {
  const { currentCompanyId } = useCurrentTenant();

  return useQuery<AiSettingsResponse>({
    queryKey: qk.ai.settings(currentCompanyId ?? ""),
    queryFn: () => endpoints.aiSettings.get() as Promise<AiSettingsResponse>,
    enabled: !!currentCompanyId,
  });
}
