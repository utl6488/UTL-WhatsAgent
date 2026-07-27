"use client";

import { useQuery } from "@tanstack/react-query";
import { endpoints } from "@/lib/api/endpoints";

export interface ServiceHealth {
  name: string;
  status: "healthy" | "degraded" | "down";
  latencyMs: number;
  uptimePercent: number;
  lastChecked: string;
}

export interface SystemHealthResponse {
  overall: "healthy" | "degraded" | "down";
  services: ServiceHealth[];
  timestamp: string;
}

export function useSystemHealth() {
  return useQuery({
    queryKey: ["admin", "system", "health"],
    queryFn: async () => {
      const res = await endpoints.admin.systemHealth();
      return res as unknown as SystemHealthResponse;
    },
    refetchInterval: 15_000,
    refetchIntervalInBackground: false,
  });
}
