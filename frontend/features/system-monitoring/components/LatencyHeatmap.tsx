"use client";

import { cn } from "@/lib/utils";
import { ChartCard } from "@/components/charts/ChartCard";
import { useSystemMetrics } from "../hooks/useSystemMetrics";

function getLatencyColor(ms: number): string {
  if (ms < 100) return "bg-green-100 text-green-800 dark:bg-green-900/30 dark:text-green-300";
  if (ms < 300) return "bg-yellow-100 text-yellow-800 dark:bg-yellow-900/30 dark:text-yellow-300";
  return "bg-red-100 text-red-800 dark:bg-red-900/30 dark:text-red-300";
}

export function LatencyHeatmap() {
  const { data, isLoading } = useSystemMetrics();

  return (
    <ChartCard
      title="Latency by Endpoint"
      description="P50 / P95 / P99 latency (ms)"
      loading={isLoading}
    >
      <div className="overflow-x-auto">
        <table className="w-full text-xs">
          <thead>
            <tr className="border-b text-left text-muted-foreground">
              <th className="px-3 py-2 font-medium">Endpoint</th>
              <th className="px-3 py-2 font-medium text-center">P50</th>
              <th className="px-3 py-2 font-medium text-center">P95</th>
              <th className="px-3 py-2 font-medium text-center">P99</th>
            </tr>
          </thead>
          <tbody>
            {(data?.latency ?? []).map((row) => (
              <tr key={row.endpoint} className="border-b last:border-0">
                <td className="px-3 py-2 font-mono">{row.endpoint}</td>
                <td className="px-3 py-2 text-center">
                  <span
                    className={cn(
                      "inline-block rounded px-2 py-0.5 font-mono",
                      getLatencyColor(row.p50)
                    )}
                  >
                    {row.p50}
                  </span>
                </td>
                <td className="px-3 py-2 text-center">
                  <span
                    className={cn(
                      "inline-block rounded px-2 py-0.5 font-mono",
                      getLatencyColor(row.p95)
                    )}
                  >
                    {row.p95}
                  </span>
                </td>
                <td className="px-3 py-2 text-center">
                  <span
                    className={cn(
                      "inline-block rounded px-2 py-0.5 font-mono",
                      getLatencyColor(row.p99)
                    )}
                  >
                    {row.p99}
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </ChartCard>
  );
}
