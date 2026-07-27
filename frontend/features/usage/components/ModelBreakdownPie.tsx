"use client";

import { ChartCard } from "@/components/charts/ChartCard";
import { PieChart } from "@/components/charts/PieChart";
import { useCostBreakdown } from "../hooks/useCostBreakdown";

export function ModelBreakdownPie() {
  const { data, isLoading } = useCostBreakdown();

  const chartData = (data?.data as Record<string, unknown>[] | undefined) ?? [];

  return (
    <ChartCard
      title="Usage by Model"
      description="Token distribution across AI models"
      loading={isLoading}
    >
      <PieChart data={chartData} nameKey="model" valueKey="tokens" />
    </ChartCard>
  );
}
