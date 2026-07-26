"use client";

import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
  SheetDescription,
} from "@/components/ui/sheet";
import { Badge } from "@/components/ui/badge";
import { ScrollArea } from "@/components/ui/scroll-area";
import type { KbChunk } from "../types";

interface KbChunkViewerProps {
  chunk: KbChunk | null;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

export function KbChunkViewer({
  chunk,
  open,
  onOpenChange,
}: KbChunkViewerProps) {
  if (!chunk) return null;

  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent side="right" className="sm:max-w-lg">
        <SheetHeader>
          <SheetTitle>Chunk #{chunk.index + 1}</SheetTitle>
          <SheetDescription>
            Full chunk content and metadata
          </SheetDescription>
        </SheetHeader>

        <div className="flex flex-1 flex-col gap-4 overflow-hidden p-4">
          {/* Metadata */}
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant="secondary">
              {chunk.tokenCount} tokens
            </Badge>
            <Badge
              variant={
                chunk.embeddingStatus === "embedded"
                  ? "default"
                  : chunk.embeddingStatus === "pending"
                    ? "secondary"
                    : "destructive"
              }
            >
              {chunk.embeddingStatus}
            </Badge>
          </div>

          {/* Full text content */}
          <ScrollArea className="flex-1 rounded-md border p-4">
            <pre className="whitespace-pre-wrap font-sans text-sm leading-relaxed">
              {chunk.text}
            </pre>
          </ScrollArea>

          {/* Additional metadata if present */}
          {chunk.metadata && Object.keys(chunk.metadata).length > 0 && (
            <div className="space-y-1">
              <p className="text-xs font-medium text-muted-foreground">
                Metadata
              </p>
              <pre className="rounded-md bg-muted p-2 text-xs">
                {JSON.stringify(chunk.metadata, null, 2)}
              </pre>
            </div>
          )}
        </div>
      </SheetContent>
    </Sheet>
  );
}
