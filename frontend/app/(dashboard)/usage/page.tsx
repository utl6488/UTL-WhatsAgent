import type { Metadata } from "next";
import { UsagePageClient } from "@/features/usage/components/UsagePageClient";

export const metadata: Metadata = {
  title: "Usage",
};

export default function UsagePage() {
  return <UsagePageClient />;
}
