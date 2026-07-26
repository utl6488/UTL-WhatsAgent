"use client";

import { ArrowLeft } from "lucide-react";
import Link from "next/link";
import { PageHeader } from "@/components/layout/PageHeader";
import { Button } from "@/components/ui/button";
import { KbDocumentDetail } from "./KbDocumentDetail";

interface DocumentDetailPageClientProps {
  documentId: string;
}

export function DocumentDetailPageClient({
  documentId,
}: DocumentDetailPageClientProps) {
  return (
    <div className="space-y-6">
      <PageHeader
        title="Document Details"
        actions={
          <Button
            variant="outline"
            size="sm"
            render={<Link href="/knowledge-base" />}
          >
            <ArrowLeft className="size-4" />
            Back to Knowledge Base
          </Button>
        }
      />

      <KbDocumentDetail documentId={documentId} />
    </div>
  );
}
