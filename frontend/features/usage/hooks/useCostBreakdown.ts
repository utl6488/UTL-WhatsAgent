"use client";

import { useQuery } from "@tanstack/react-query";
import { qk } from "@/lib/query/keys";
import { endpoints } from "@/lib/api/endpoints";
import { useCurrentTenant } from "@/features/auth/hooks/useCurrentTenant";

export interface ModelCostBreakdown {
  model: string;
  tokens: number;
  cost: number;
  percentage: number;
}

export function useCostBreakdown() {
  const { currentCompanyId } = useCurrentTenant();

  return useQuery({
    queryKey: qk.usage.cost(currentCompanyId ?? ""),
    queryFn: () =>
      endpoints.usage.cost() as Promise<{ data: ModelCostBreakdown[] }>,
    enabled: !!currentCompanyId,
  });
}
