"use client";

import { useQuery } from "@tanstack/react-query";
import { endpoints } from "@/lib/api/endpoints";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Separator } from "@/components/ui/separator";
import { LoadingState } from "@/components/feedback/LoadingState";
import { IndexStatusBadge } from "./IndexStatusBadge";
import { ReindexButton } from "./ReindexButton";
import { DeleteDocumentButton } from "./DeleteDocumentButton";
import { KbChunkList } from "./KbChunkList";
import type { KbDocument } from "../types";

interface KbDocumentDetailProps {
  documentId: string;
}

export function KbDocumentDetail({ documentId }: KbDocumentDetailProps) {
  const { data: document, isLoading } = useQuery<KbDocument>({
    queryKey: ["kb", "detail", documentId],
    queryFn: () =>
      endpoints.knowledgeBase.detail(documentId) as Promise<KbDocument>,
    enabled: !!documentId,
  });

  if (isLoading) {
    return <LoadingState message="Loading document details..." />;
  }

  if (!document) {
    return (
      <p className="py-8 text-center text-sm text-muted-foreground">
        Document not found.
      </p>
    );
  }

  return (
    <div className="space-y-6">
      {/* Metadata Card */}
      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <CardTitle className="text-lg">{document.name}</CardTitle>
          <div className="flex items-center gap-2">
            <ReindexButton documentId={documentId} />
            <DeleteDocumentButton document={document} />
          </div>
        </CardHeader>
        <CardContent>
          <dl className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-4">
            <MetadataItem label="File Type" value={document.fileType.toUpperCase()} />
            <MetadataItem label="Size" value={formatFileSize(document.size)} />
            <MetadataItem
              label="Chunks"
              value={document.chunkCount.toLocaleString()}
            />
            <MetadataItem label="Status">
              <IndexStatusBadge status={document.status} />
            </MetadataItem>
            <MetadataItem
              label="Uploaded"
              value={new Date(document.uploadedAt).toLocaleDateString()}
            />
            <MetadataItem
              label="Last Indexed"
              value={
                document.lastIndexedAt
                  ? new Date(document.lastIndexedAt).toLocaleDateString()
                  : "Never"
              }
            />
          </dl>
        </CardContent>
      </Card>

      <Separator />

      {/* Chunks Section */}
      <div className="space-y-3">
        <h2 className="text-lg font-semibold">Chunks</h2>
        <KbChunkList documentId={documentId} />
      </div>
    </div>
  );
}

function MetadataItem({
  label,
  value,
  children,
}: {
  label: string;
  value?: string;
  children?: React.ReactNode;
}) {
  return (
    <div className="space-y-0.5">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="text-sm font-medium">{children ?? value}</dd>
    </div>
  );
}

function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}
