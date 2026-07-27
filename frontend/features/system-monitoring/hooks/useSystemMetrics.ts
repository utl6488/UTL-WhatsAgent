"use client";

import { useQuery } from "@tanstack/react-query";
import { endpoints } from "@/lib/api/endpoints";

export interface QueueMetric {
  name: string;
  depth: number;
  consumers: number;
}

export interface ErrorRatePoint {
  time: string;
  rate: number;
}

export interface LatencyEndpoint {
  endpoint: string;
  p50: number;
  p95: number;
  p99: number;
}

export interface SystemMetricsResponse {
  queues: QueueMetric[];
  errorRate: ErrorRatePoint[];
  latency: LatencyEndpoint[];
}

export function useSystemMetrics() {
  return useQuery({
    queryKey: ["admin", "system", "metrics"],
    queryFn: async () => {
      const res = await endpoints.admin.systemMetrics();
      return res as unknown as SystemMetricsResponse;
    },
    refetchInterval: 15_000,
    refetchIntervalInBackground: false,
  });
}
