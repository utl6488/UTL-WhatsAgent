"use client";

import { useQuery } from "@tanstack/react-query";
import { qk } from "@/lib/query/keys";
import { endpoints } from "@/lib/api/endpoints";
import { useCurrentTenant } from "@/features/auth/hooks/useCurrentTenant";

export interface AnalyticsOverview {
  totalConversations: number;
  avgPerDay: number;
  peakDay: string;
  avgResolutionTime: number; // minutes
  firstResponseTime: number; // seconds
  aiResolutionRate: number; // percentage
  csatScore: number; // 0-100
}

export function useAnalyticsOverview(range: { from: string; to: string }) {
  const { currentCompanyId } = useCurrentTenant();

  return useQuery({
    queryKey: qk.analytics.overview(currentCompanyId ?? "", range),
    queryFn: () =>
      endpoints.analytics.overview({
        companyId: currentCompanyId ?? "",
        from: range.from,
        to: range.to,
      }),
    enabled: !!currentCompanyId,
  });
}
