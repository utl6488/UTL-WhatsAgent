"use client";

import { useQuery } from "@tanstack/react-query";
import { qk } from "@/lib/query/keys";
import { endpoints } from "@/lib/api/endpoints";
import { useCurrentTenant } from "@/features/auth/hooks/useCurrentTenant";

export interface CsatDataPoint {
  date: string;
  score: number;
}

export function useCsat(range: { from: string; to: string }) {
  const { currentCompanyId } = useCurrentTenant();

  return useQuery({
    queryKey: qk.analytics.csat(currentCompanyId ?? "", range),
    queryFn: () =>
      endpoints.analytics.csat({
        companyId: currentCompanyId ?? "",
        from: range.from,
        to: range.to,
      }),
    enabled: !!currentCompanyId,
  });
}
