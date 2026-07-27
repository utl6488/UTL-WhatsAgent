"use client";

import { ChartCard } from "@/components/charts/ChartCard";
import { LineChart } from "@/components/charts/LineChart";
import { useTokenUsage } from "../hooks/useTokenUsage";
import { useUsageSocket } from "../hooks/useUsageSocket";
import { cn } from "@/lib/utils";
import { Activity } from "lucide-react";

export function TokenUsageChart() {
  const { data, isLoading } = useTokenUsage();
  const { liveUsage } = useUsageSocket();

  const chartData = (data?.data as Record<string, unknown>[] | undefined) ?? [];

  return (
    <ChartCard
      title="Token Consumption"
      description="Daily token usage over time"
      loading={isLoading}
      action={
        <div className="flex items-center gap-2 text-xs text-muted-foreground">
          <Activity className="size-3 text-green-500 animate-pulse" />
          <span>Live</span>
        </div>
      }
    >
      <div className="space-y-4">
        {/* Live counter */}
        <div
          className={cn(
            "flex items-center gap-4 rounded-lg border bg-muted/50 px-4 py-3"
          )}
        >
          <div className="flex flex-col">
            <span className="text-xs font-medium text-muted-foreground">
              Today (live)
            </span>
            <span className="text-lg font-semibold tabular-nums">
              {liveUsage.tokens.toLocaleString()} tokens
            </span>
          </div>
          <div className="flex flex-col">
            <span className="text-xs font-medium text-muted-foreground">
              Cost (live)
            </span>
            <span className="text-lg font-semibold tabular-nums">
              ${liveUsage.cost.toFixed(4)}
            </span>
          </div>
        </div>

        {/* Line chart */}
        <LineChart
          data={chartData}
          xKey="date"
          yKey="tokens"
        />
      </div>
    </ChartCard>
  );
}
