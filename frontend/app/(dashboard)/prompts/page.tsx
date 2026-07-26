import type { Metadata } from "next";
import { PromptsPageClient } from "@/features/prompts/components/PromptsPageClient";

export const metadata: Metadata = {
  title: "Prompts",
};

export default function PromptsPage() {
  return <PromptsPageClient />;
}
