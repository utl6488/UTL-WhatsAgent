"use client";

import { cn } from "@/lib/utils";
import { ChartCard } from "@/components/charts/ChartCard";
import { useTenantHealth } from "../hooks/useTenantHealth";

const statusStyles = {
  healthy: "bg-green-100 text-green-800 dark:bg-green-900/30 dark:text-green-400",
  degraded: "bg-yellow-100 text-yellow-800 dark:bg-yellow-900/30 dark:text-yellow-400",
  down: "bg-red-100 text-red-800 dark:bg-red-900/30 dark:text-red-400",
} as const;

export function TenantHealthTable() {
  const { data, isLoading } = useTenantHealth();

  return (
    <ChartCard title="Tenant Health" description="Per-tenant performance overview" loading={isLoading}>
      <div className="overflow-x-auto">
        <table className="w-full text-xs">
          <thead>
            <tr className="border-b text-left text-muted-foreground">
              <th className="px-3 py-2 font-medium">Tenant</th>
              <th className="px-3 py-2 font-medium text-right">Conversations/day</th>
              <th className="px-3 py-2 font-medium text-right">Error Rate</th>
              <th className="px-3 py-2 font-medium text-right">Avg Latency</th>
              <th className="px-3 py-2 font-medium text-center">Status</th>
            </tr>
          </thead>
          <tbody>
            {(data?.tenants ?? []).map((tenant) => (
              <tr key={tenant.tenantId} className="border-b last:border-0">
                <td className="px-3 py-2 font-medium">{tenant.tenantName}</td>
                <td className="px-3 py-2 text-right tabular-nums">
                  {tenant.conversationsPerDay.toLocaleString()}
                </td>
                <td className="px-3 py-2 text-right tabular-nums">
                  {(tenant.errorRate * 100).toFixed(2)}%
                </td>
                <td className="px-3 py-2 text-right tabular-nums">
                  {tenant.avgLatencyMs}ms
                </td>
                <td className="px-3 py-2 text-center">
                  <span
                    className={cn(
                      "inline-block rounded px-2 py-0.5 text-[10px] font-medium uppercase",
                      statusStyles[tenant.status]
                    )}
                  >
                    {tenant.status}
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
