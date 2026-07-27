import type { Metadata } from "next";
import { SystemMonitoringPageClient } from "@/features/system-monitoring/components/SystemMonitoringPageClient";

export const metadata: Metadata = {
  title: "System Monitoring",
};

export default function SystemPage() {
  return <SystemMonitoringPageClient />;
}
