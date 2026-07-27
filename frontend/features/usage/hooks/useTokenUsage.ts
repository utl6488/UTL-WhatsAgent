"use client";

import { useQuery } from "@tanstack/react-query";
import { qk } from "@/lib/query/keys";
import { endpoints } from "@/lib/api/endpoints";
import { useCurrentTenant } from "@/features/auth/hooks/useCurrentTenant";

export interface TokenUsageDataPoint {
  date: string;
  tokens: number;
  cost: number;
}

export function useTokenUsage(range?: { from: string; to: string }) {
  const { currentCompanyId } = useCurrentTenant();

  return useQuery({
    queryKey: qk.usage.tokens(currentCompanyId ?? "", range),
    queryFn: () =>
      endpoints.usage.tokens({
        ...(range?.from && { from: range.from }),
        ...(range?.to && { to: range.to }),
      }) as Promise<{ data: TokenUsageDataPoint[] }>,
    enabled: !!currentCompanyId,
  });
}
