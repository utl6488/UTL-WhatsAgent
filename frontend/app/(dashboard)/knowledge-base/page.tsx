import type { Metadata } from "next";
import { KnowledgeBasePageClient } from "@/features/knowledge-base/components/KnowledgeBasePageClient";

export const metadata: Metadata = {
  title: "Knowledge Base",
};

export default function KnowledgeBasePage() {
  return <KnowledgeBasePageClient />;
}
