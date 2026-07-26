"use client";

import { CheckCircle2, XCircle, Loader2, RotateCw, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import type { UploadEntry } from "../types";

interface KbUploadProgressListProps {
  uploads: UploadEntry[];
  onRetry: (index: number) => void;
  onClearCompleted: () => void;
}

export function KbUploadProgressList({
  uploads,
  onRetry,
  onClearCompleted,
}: KbUploadProgressListProps) {
  if (uploads.length === 0) return null;

  const hasCompleted = uploads.some((u) => u.status === "complete");

  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between">
        <p className="text-sm font-medium">
          Uploads ({uploads.filter((u) => u.status === "uploading").length} active)
        </p>
        {hasCompleted && (
          <Button
            variant="ghost"
            size="sm"
            onClick={onClearCompleted}
            className="h-7 text-xs"
          >
            <X className="size-3" />
            Clear completed
          </Button>
        )}
      </div>

      <div className="space-y-1.5">
        {uploads.map((entry, index) => (
          <UploadProgressItem
            key={`${entry.file.name}-${index}`}
            entry={entry}
            onRetry={() => onRetry(index)}
          />
        ))}
      </div>
    </div>
  );
}

function UploadProgressItem({
  entry,
  onRetry,
}: {
  entry: UploadEntry;
  onRetry: () => void;
}) {
  return (
    <div className="flex items-center gap-3 rounded-md border p-2.5">
      <StatusIcon status={entry.status} />

      <div className="min-w-0 flex-1">
        <p className="truncate text-sm">{entry.file.name}</p>

        {entry.status === "uploading" && (
          <div className="mt-1.5 h-1.5 w-full overflow-hidden rounded-full bg-muted">
            <div
              className="h-full rounded-full bg-primary transition-all duration-300"
              style={{ width: `${entry.progress}%` }}
              role="progressbar"
              aria-valuenow={entry.progress}
              aria-valuemin={0}
              aria-valuemax={100}
            />
          </div>
        )}

        {entry.status === "failed" && entry.error && (
          <p className="mt-0.5 text-xs text-destructive">{entry.error}</p>
        )}
      </div>

      <div className="shrink-0 text-xs text-muted-foreground">
        {entry.status === "uploading" && `${entry.progress}%`}
      </div>

      {entry.status === "failed" && (
        <Button
          variant="ghost"
          size="icon-sm"
          onClick={onRetry}
          aria-label={`Retry upload of ${entry.file.name}`}
        >
          <RotateCw className="size-3.5" />
        </Button>
      )}
    </div>
  );
}

function StatusIcon({ status }: { status: UploadEntry["status"] }) {
  const iconClass = "size-4 shrink-0";

  switch (status) {
    case "uploading":
      return (
        <Loader2 className={cn(iconClass, "animate-spin text-primary")} />
      );
    case "complete":
      return (
        <CheckCircle2 className={cn(iconClass, "text-emerald-600")} />
      );
    case "failed":
      return <XCircle className={cn(iconClass, "text-destructive")} />;
  }
}
