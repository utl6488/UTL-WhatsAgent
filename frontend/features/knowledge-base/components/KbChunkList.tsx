"use client";

import { useRef, useState } from "react";
import { useVirtualizer } from "@tanstack/react-virtual";
import { cn } from "@/lib/utils";
import { useKbChunks } from "../hooks/useKbChunks";
import { KbChunkViewer } from "./KbChunkViewer";
import { LoadingState } from "@/components/feedback/LoadingState";
import { EmptyState } from "@/components/feedback/EmptyState";
import { Layers } from "lucide-react";
import type { KbChunk } from "../types";

interface KbChunkListProps {
  documentId: string;
}

export function KbChunkList({ documentId }: KbChunkListProps) {
  const { data, isLoading } = useKbChunks(documentId);
  const parentRef = useRef<HTMLDivElement>(null);
  const [selectedChunk, setSelectedChunk] = useState<KbChunk | null>(null);

  const chunks = data?.data ?? [];

  const virtualizer = useVirtualizer({
    count: chunks.length,
    getScrollElement: () => parentRef.current,
    estimateSize: () => 72,
    overscan: 20,
  });

  if (isLoading) {
    return <LoadingState message="Loading chunks..." />;
  }

  if (chunks.length === 0) {
    return (
      <EmptyState
        icon={<Layers className="size-5" />}
        title="No chunks"
        description="This document hasn't been chunked yet. Try reindexing."
      />
    );
  }

  return (
    <>
      <div className="space-y-2">
        <p className="text-sm text-muted-foreground">
          {chunks.length.toLocaleString()} chunks
        </p>

        <div
          ref={parentRef}
          className="h-[500px] overflow-auto rounded-md border"
        >
          <div
            className="relative w-full"
            style={{ height: `${virtualizer.getTotalSize()}px` }}
          >
            {virtualizer.getVirtualItems().map((virtualRow) => {
              const chunk = chunks[virtualRow.index];
              return (
                <div
                  key={virtualRow.key}
                  className={cn(
                    "absolute left-0 top-0 w-full cursor-pointer border-b px-4 py-3 transition-colors hover:bg-muted/50"
                  )}
                  style={{
                    height: `${virtualRow.size}px`,
                    transform: `translateY(${virtualRow.start}px)`,
                  }}
                  role="button"
                  tabIndex={0}
                  onClick={() => setSelectedChunk(chunk)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" || e.key === " ") {
                      e.preventDefault();
                      setSelectedChunk(chunk);
                    }
                  }}
                  aria-label={`View chunk ${chunk.index + 1}`}
                >
                  <div className="flex items-start gap-3">
                    <span className="shrink-0 rounded bg-muted px-1.5 py-0.5 text-xs font-mono text-muted-foreground">
                      #{chunk.index + 1}
                    </span>
                    <p className="line-clamp-2 flex-1 text-sm leading-snug">
                      {chunk.text}
                    </p>
                    <span className="shrink-0 text-xs text-muted-foreground">
                      {chunk.tokenCount} tok
                    </span>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </div>

      <KbChunkViewer
        chunk={selectedChunk}
        open={!!selectedChunk}
        onOpenChange={(open) => {
          if (!open) setSelectedChunk(null);
        }}
      />
    </>
  );
}
