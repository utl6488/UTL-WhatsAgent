"use client";

import { Loader2, RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useReindexDocument } from "../hooks/useReindexDocument";
import { useIndexingProgress } from "../hooks/useIndexingProgress";

interface ReindexButtonProps {
  documentId: string;
  className?: string;
}

export function ReindexButton({ documentId, className }: ReindexButtonProps) {
  const { mutate, isPending } = useReindexDocument(documentId);
  const { isIndexing } = useIndexingProgress(documentId);

  const disabled = isPending || isIndexing;

  return (
    <Button
      variant="outline"
      size="sm"
      className={className}
      disabled={disabled}
      onClick={() => mutate()}
    >
      {isPending || isIndexing ? (
        <Loader2 className="size-4 animate-spin" />
      ) : (
        <RefreshCw className="size-4" />
      )}
      {isIndexing ? "Indexing…" : "Reindex"}
    </Button>
  );
}
