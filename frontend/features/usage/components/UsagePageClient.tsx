"use client";

import { PageHeader } from "@/components/layout/PageHeader";
import { TokenUsageChart } from "./TokenUsageChart";
import { ModelBreakdownPie } from "./ModelBreakdownPie";
import { CostProjectionCard } from "./CostProjectionCard";
import { UsageAlertsPanel } from "./UsageAlertsPanel";
import { UsageTable } from "./UsageTable";

export function UsagePageClient() {
  return (
    <div className="space-y-6">
      <PageHeader
        title="AI Usage"
        description="Monitor token consumption, costs, and set usage alerts"
      />

      {/* Cost projection */}
      <CostProjectionCard />

      {/* Charts */}
      <div className="grid gap-6 xl:grid-cols-2">
        <TokenUsageChart />
        <ModelBreakdownPie />
      </div>

      {/* Alerts + Table */}
      <div className="grid gap-6 xl:grid-cols-2">
        <UsageAlertsPanel />
        <UsageTable />
      </div>
    </div>
  );
}
