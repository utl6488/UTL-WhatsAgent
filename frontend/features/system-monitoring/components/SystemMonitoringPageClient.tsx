"use client";

import { PageHeader } from "@/components/layout/PageHeader";
import { SystemHealthGrid } from "./SystemHealthGrid";
import { QueueDepthChart } from "./QueueDepthChart";
import { ErrorRateChart } from "./ErrorRateChart";
import { LatencyHeatmap } from "./LatencyHeatmap";
import { TenantHealthTable } from "./TenantHealthTable";

export function SystemMonitoringPageClient() {
  return (
    <div className="space-y-6">
      <PageHeader
        title="System Health"
        description="Real-time platform monitoring — auto-refreshes every 15s"
      />

      <SystemHealthGrid />

      <div className="grid gap-6 xl:grid-cols-2">
        <QueueDepthChart />
        <ErrorRateChart />
      </div>

      <LatencyHeatmap />

      <TenantHealthTable />
    </div>
  );
}
