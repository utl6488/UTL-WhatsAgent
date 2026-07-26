"use client";

import { useState, useMemo } from "react";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
} from "@/components/ui/dialog";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { ScrollArea } from "@/components/ui/scroll-area";
import { cn } from "@/lib/utils";
import type { PromptVersion } from "../types";

interface VersionDiffViewProps {
  versions: PromptVersion[];
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

function computeDiff(
  oldLines: string[],
  newLines: string[]
): { type: "added" | "removed" | "unchanged"; text: string }[] {
  const result: { type: "added" | "removed" | "unchanged"; text: string }[] =
    [];
  const maxLen = Math.max(oldLines.length, newLines.length);

  for (let i = 0; i < maxLen; i++) {
    const oldLine = oldLines[i];
    const newLine = newLines[i];

    if (oldLine === undefined) {
      result.push({ type: "added", text: newLine });
    } else if (newLine === undefined) {
      result.push({ type: "removed", text: oldLine });
    } else if (oldLine === newLine) {
      result.push({ type: "unchanged", text: oldLine });
    } else {
      result.push({ type: "removed", text: oldLine });
      result.push({ type: "added", text: newLine });
    }
  }

  return result;
}

export function VersionDiffView({
  versions,
  open,
  onOpenChange,
}: VersionDiffViewProps) {
  const [leftId, setLeftId] = useState(versions[1]?.id ?? "");
  const [rightId, setRightId] = useState(versions[0]?.id ?? "");

  const leftVersion = versions.find((v) => v.id === leftId);
  const rightVersion = versions.find((v) => v.id === rightId);

  const diffLines = useMemo(() => {
    if (!leftVersion || !rightVersion) return [];
    const oldLines = leftVersion.content.split("\n");
    const newLines = rightVersion.content.split("\n");
    return computeDiff(oldLines, newLines);
  }, [leftVersion, rightVersion]);

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-3xl">
        <DialogHeader>
          <DialogTitle>Compare Versions</DialogTitle>
          <DialogDescription>
            View differences between two versions of this prompt.
          </DialogDescription>
        </DialogHeader>

        <div className="flex items-center gap-4">
          <div className="flex items-center gap-2">
            <span className="text-xs text-muted-foreground">From:</span>
            <Select value={leftId} onValueChange={(v) => { if (v) setLeftId(v); }}>
              <SelectTrigger className="w-32">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {versions.map((v) => (
                  <SelectItem key={v.id} value={v.id}>
                    v{v.version}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="flex items-center gap-2">
            <span className="text-xs text-muted-foreground">To:</span>
            <Select value={rightId} onValueChange={(v) => { if (v) setRightId(v); }}>
              <SelectTrigger className="w-32">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {versions.map((v) => (
                  <SelectItem key={v.id} value={v.id}>
                    v{v.version}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
        </div>

        <ScrollArea className="h-[400px] rounded-md border">
          <div className="p-3 font-mono text-xs">
            {diffLines.map((line, i) => (
              <div
                key={i}
                className={cn(
                  "px-2 py-0.5 whitespace-pre-wrap",
                  line.type === "added" &&
                    "bg-green-50 text-green-800 dark:bg-green-950/30 dark:text-green-300",
                  line.type === "removed" &&
                    "bg-red-50 text-red-800 dark:bg-red-950/30 dark:text-red-300"
                )}
              >
                <span className="mr-2 inline-block w-3 select-none text-muted-foreground">
                  {line.type === "added"
                    ? "+"
                    : line.type === "removed"
                      ? "-"
                      : " "}
                </span>
                {line.text}
              </div>
            ))}
            {diffLines.length === 0 && (
              <p className="py-8 text-center text-muted-foreground">
                Select two versions to compare.
              </p>
            )}
          </div>
        </ScrollArea>
      </DialogContent>
    </Dialog>
  );
}
