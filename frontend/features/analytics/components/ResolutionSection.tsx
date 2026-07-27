"use client";

import { ChartCard } from "@/components/charts/ChartCard";
import { BarChart } from "@/components/charts/BarChart";
import { StatCard } from "@/components/charts/StatCard";
import { EmptyState } from "@/components/feedback/EmptyState";
import { Clock, Zap, Bot } from "lucide-react";
import { useAnalyticsOverview } from "../hooks/useAnalyticsOverview";
import { useVolume } from "../hooks/useVolume";
import { ExportButton } from "./ExportButton";

interface ResolutionSectionProps {
  range: { from: string; to: string };
}

export function ResolutionSection({ range }: ResolutionSectionProps) {
  const { data: overview, isLoading: overviewLoading } =
    useAnalyticsOverview(range);
  const { data: volumeData, isLoading: volumeLoading } = useVolume(range);

  const overviewStats = overview as Record<string, unknown> | undefined;
  const chartData = (volumeData as Record<string, unknown>[] | undefined) ?? [];

  return (
    <div className="space-y-4">
      <div className="grid gap-4 sm:grid-cols-3">
        <StatCard
          value={
            overviewStats?.avgResolutionTime
              ? `${overviewStats.avgResolutionTime}m`
              : "—"
          }
          label="Avg Resolution Time"
          icon={<Clock className="size-4" />}
          className={overviewLoading ? "animate-pulse" : ""}
        />
        <StatCard
          value={
            overviewStats?.firstResponseTime
              ? `${overviewStats.firstResponseTime}s`
              : "—"
          }
          label="First Response Time"
          icon={<Zap className="size-4" />}
          className={overviewLoading ? "animate-pulse" : ""}
        />
        <StatCard
          value={
            overviewStats?.aiResolutionRate
              ? `${overviewStats.aiResolutionRate}%`
              : "—"
          }
          label="AI Resolution Rate"
          icon={<Bot className="size-4" />}
          className={overviewLoading ? "animate-pulse" : ""}
        />
      </div>
      <ChartCard
        title="Resolution Rates"
        description="Daily resolution breakdown"
        loading={volumeLoading}
        action={
          chartData.length > 0 ? (
            <ExportButton
              data={chartData}
              filename="resolution-rates"
              columns={{ date: "Date", count: "Resolved" }}
            />
          ) : undefined
        }
      >
        {chartData.length > 0 ? (
          <BarChart data={chartData} xKey="date" yKey="count" />
        ) : (
          <EmptyState
            title="No resolution data"
            description="No resolution data available for this period."
          />
        )}
      </ChartCard>
    </div>
  );
}
