"use client";

import { useQuery } from "@tanstack/react-query";
import { qk } from "@/lib/query/keys";
import { endpoints } from "@/lib/api/endpoints";
import { useCurrentTenant } from "@/features/auth/hooks/useCurrentTenant";

export interface VolumeDataPoint {
  date: string;
  count: number;
}

export function useVolume(range: { from: string; to: string }) {
  const { currentCompanyId } = useCurrentTenant();

  return useQuery({
    queryKey: qk.analytics.volume(currentCompanyId ?? "", range),
    queryFn: () =>
      endpoints.analytics.volume({
        companyId: currentCompanyId ?? "",
        from: range.from,
        to: range.to,
      }),
    enabled: !!currentCompanyId,
  });
}
