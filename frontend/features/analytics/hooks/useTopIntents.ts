"use client";

import { useQuery } from "@tanstack/react-query";
import { qk } from "@/lib/query/keys";
import { endpoints } from "@/lib/api/endpoints";
import { useCurrentTenant } from "@/features/auth/hooks/useCurrentTenant";

export interface IntentStat {
  name: string;
  count: number;
  percentage: number;
  trend: number; // percentage change
}

export function useTopIntents(range: { from: string; to: string }) {
  const { currentCompanyId } = useCurrentTenant();

  return useQuery({
    queryKey: qk.analytics.intents(currentCompanyId ?? ""),
    queryFn: () =>
      endpoints.analytics.intents({
        companyId: currentCompanyId ?? "",
        from: range.from,
        to: range.to,
      }),
    enabled: !!currentCompanyId,
  });
}
