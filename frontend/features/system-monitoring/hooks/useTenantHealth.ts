"use client";

import { useQuery } from "@tanstack/react-query";
import { endpoints } from "@/lib/api/endpoints";

export interface TenantHealthEntry {
  tenantId: string;
  tenantName: string;
  conversationsPerDay: number;
  errorRate: number;
  avgLatencyMs: number;
  status: "healthy" | "degraded" | "down";
}

export interface TenantHealthResponse {
  tenants: TenantHealthEntry[];
}

export function useTenantHealth() {
  return useQuery({
    queryKey: ["admin", "system", "tenant-health"],
    queryFn: async () => {
      const res = await endpoints.admin.tenantHealth();
      return res as unknown as TenantHealthResponse;
    },
    refetchInterval: 15_000,
    refetchIntervalInBackground: false,
  });
}
