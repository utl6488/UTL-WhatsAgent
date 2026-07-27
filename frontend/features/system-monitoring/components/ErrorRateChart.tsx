"use client";

import { ChartCard } from "@/components/charts/ChartCard";
import { LineChart } from "@/components/charts/LineChart";
import { useSystemMetrics } from "../hooks/useSystemMetrics";

export function ErrorRateChart() {
  const { data, isLoading } = useSystemMetrics();

  const chartData = (data?.errorRate ?? []).map((point) => ({
    time: point.time,
    rate: point.rate,
  }));

  return (
    <ChartCard
      title="Error Rate"
      description="Errors per minute (last hour)"
      loading={isLoading}
    >
      <LineChart
        data={chartData}
        xKey="time"
        yKey="rate"
        color="hsl(0 72% 51%)"
      />
    </ChartCard>
  );
}
