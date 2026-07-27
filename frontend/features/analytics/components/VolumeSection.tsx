"use client";

import { ChartCard } from "@/components/charts/ChartCard";
import { LineChart } from "@/components/charts/LineChart";
import { StatCard } from "@/components/charts/StatCard";
import { EmptyState } from "@/components/feedback/EmptyState";
import { BarChart3 } from "lucide-react";
import { useVolume } from "../hooks/useVolume";
import { useAnalyticsOverview } from "../hooks/useAnalyticsOverview";
import { ExportButton } from "./ExportButton";

interface VolumeSectionProps {
  range: { from: string; to: string };
}

export function VolumeSection({ range }: VolumeSectionProps) {
  const { data: volumeData, isLoading: volumeLoading } = useVolume(range);
  const { data: overview, isLoading: overviewLoading } =
    useAnalyticsOverview(range);

  const chartData = (volumeData as Record<string, unknown>[] | undefined) ?? [];
  const overviewStats = overview as Record<string, unknown> | undefined;

  return (
    <div className="space-y-4">
      <div className="grid gap-4 sm:grid-cols-3">
        <StatCard
          value={overviewStats?.totalConversations as string ?? "—"}
          label="Total Conversations"
          icon={<BarChart3 className="size-4" />}
          className={overviewLoading ? "animate-pulse" : ""}
        />
        <StatCard
          value={overviewStats?.avgPerDay as string ?? "—"}
          label="Avg / Day"
          className={overviewLoading ? "animate-pulse" : ""}
        />
        <StatCard
          value={overviewStats?.peakDay as string ?? "—"}
          label="Peak Day"
          className={overviewLoading ? "animate-pulse" : ""}
        />
      </div>
      <ChartCard
        title="Conversation Volume"
        description="Messages over time"
        loading={volumeLoading}
        action={
          chartData.length > 0 ? (
            <ExportButton
              data={chartData}
              filename="conversation-volume"
              columns={{ date: "Date", count: "Count" }}
            />
          ) : undefined
        }
      >
        {chartData.length > 0 ? (
          <LineChart data={chartData} xKey="date" yKey="count" />
        ) : (
          <EmptyState
            title="No volume data"
            description="No conversations recorded in this date range."
          />
        )}
      </ChartCard>
    </div>
  );
}
