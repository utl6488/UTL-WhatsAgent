import type { Metadata } from "next";
import { DocumentDetailPageClient } from "@/features/knowledge-base/components/DocumentDetailPageClient";

export const metadata: Metadata = {
  title: "Document Details",
};

export default async function DocumentDetailPage({
  params,
}: {
  params: Promise<{ documentId: string }>;
}) {
  const { documentId } = await params;
  return <DocumentDetailPageClient documentId={documentId} />;
}
