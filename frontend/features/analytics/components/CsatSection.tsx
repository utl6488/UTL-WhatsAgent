"use client";

import { ChartCard } from "@/components/charts/ChartCard";
import { LineChart } from "@/components/charts/LineChart";
import { Gauge } from "@/components/charts/Gauge";
import { EmptyState } from "@/components/feedback/EmptyState";
import { useCsat } from "../hooks/useCsat";
import { useAnalyticsOverview } from "../hooks/useAnalyticsOverview";
import { ExportButton } from "./ExportButton";

interface CsatSectionProps {
  range: { from: string; to: string };
}

export function CsatSection({ range }: CsatSectionProps) {
  const { data: csatData, isLoading: csatLoading } = useCsat(range);
  const { data: overview, isLoading: overviewLoading } =
    useAnalyticsOverview(range);

  const chartData = (csatData as Record<string, unknown>[] | undefined) ?? [];
  const overviewStats = overview as Record<string, unknown> | undefined;
  const csatScore =
    typeof overviewStats?.csatScore === "number"
      ? overviewStats.csatScore
      : 0;

  return (
    <div className="grid gap-4 md:grid-cols-[240px_1fr]">
      <ChartCard title="CSAT Score" loading={overviewLoading}>
        <Gauge value={csatScore} label="Overall CSAT" />
      </ChartCard>
      <ChartCard
        title="CSAT Trend"
        description="Customer satisfaction over time"
        loading={csatLoading}
        action={
          chartData.length > 0 ? (
            <ExportButton
              data={chartData}
              filename="csat-trend"
              columns={{ date: "Date", score: "Score" }}
            />
          ) : undefined
        }
      >
        {chartData.length > 0 ? (
          <LineChart
            data={chartData}
            xKey="date"
            yKey="score"
            color="hsl(var(--chart-3, 30 80% 55%))"
          />
        ) : (
          <EmptyState
            title="No CSAT data"
            description="No CSAT ratings collected in this date range."
          />
        )}
      </ChartCard>
    </div>
  );
}
