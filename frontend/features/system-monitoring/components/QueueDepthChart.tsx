"use client";

import { ChartCard } from "@/components/charts/ChartCard";
import { BarChart } from "@/components/charts/BarChart";
import { useSystemMetrics } from "../hooks/useSystemMetrics";

export function QueueDepthChart() {
  const { data, isLoading } = useSystemMetrics();

  const chartData = (data?.queues ?? []).map((q) => ({
    name: q.name,
    depth: q.depth,
  }));

  return (
    <ChartCard title="Queue Depths" description="Messages pending per queue" loading={isLoading}>
      <BarChart data={chartData} xKey="name" yKey="depth" />
    </ChartCard>
  );
}
