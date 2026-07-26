import type { Metadata } from "next";
import { AiSettingsPageClient } from "@/features/ai-config/components/AiSettingsPageClient";

export const metadata: Metadata = {
  title: "AI Settings",
};

export default function AiSettingsPage() {
  return <AiSettingsPageClient />;
}
