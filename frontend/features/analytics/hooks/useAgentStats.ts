"use client";

import { useQuery } from "@tanstack/react-query";
import { qk } from "@/lib/query/keys";
import { endpoints } from "@/lib/api/endpoints";
import { useCurrentTenant } from "@/features/auth/hooks/useCurrentTenant";

export interface AgentStat {
  id: string;
  name: string;
  conversationsHandled: number;
  avgResolutionTime: number; // minutes
  csatScore: number;
}

export function useAgentStats(range: { from: string; to: string }) {
  const { currentCompanyId } = useCurrentTenant();

  return useQuery({
    queryKey: qk.analytics.agents(currentCompanyId ?? ""),
    queryFn: () =>
      endpoints.analytics.agents({
        companyId: currentCompanyId ?? "",
        from: range.from,
        to: range.to,
      }),
    enabled: !!currentCompanyId,
  });
}
