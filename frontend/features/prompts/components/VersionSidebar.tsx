"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Badge } from "@/components/ui/badge";
import { GitCompare, RotateCcw, Loader2 } from "lucide-react";
import { cn } from "@/lib/utils";
import { usePromptVersions } from "../hooks/usePromptVersions";
import { useRollbackPrompt } from "../hooks/useRollbackPrompt";
import { VersionDiffView } from "./VersionDiffView";
import type { PromptVersion } from "../types";

interface VersionSidebarProps {
  promptId: string;
  onSelectVersion: (version: PromptVersion) => void;
  activeVersionId?: string;
}

export function VersionSidebar({
  promptId,
  onSelectVersion,
  activeVersionId,
}: VersionSidebarProps) {
  const { data, isLoading } = usePromptVersions(promptId);
  const rollback = useRollbackPrompt();
  const [diffOpen, setDiffOpen] = useState(false);

  const versions = data?.data ?? [];

  if (isLoading) {
    return (
      <div className="flex items-center justify-center py-8">
        <Loader2 className="size-4 animate-spin text-muted-foreground" />
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-3">
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-medium">Versions</h3>
        <Button
          variant="outline"
          size="sm"
          onClick={() => setDiffOpen(true)}
          disabled={versions.length < 2}
        >
          <GitCompare className="size-3.5" />
          Compare
        </Button>
      </div>

      <ScrollArea className="h-[460px]">
        <div className="space-y-1.5 pr-2">
          {versions.map((version) => (
            <button
              key={version.id}
              type="button"
              onClick={() => onSelectVersion(version)}
              className={cn(
                "w-full rounded-md border p-2.5 text-left transition-colors",
                "hover:bg-muted/50",
                activeVersionId === version.id &&
                  "border-primary/50 bg-primary/5"
              )}
            >
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium">
                  v{version.version}
                </span>
                <div className="flex items-center gap-1">
                  {version.isPublished && (
                    <Badge variant="default" className="text-[10px] px-1.5 py-0">
                      Live
                    </Badge>
                  )}
                </div>
              </div>
              <div className="mt-1 text-xs text-muted-foreground">
                {version.author} ·{" "}
                {new Date(version.createdAt).toLocaleDateString()}
              </div>
              {!version.isPublished && activeVersionId !== version.id && (
                <Button
                  variant="ghost"
                  size="sm"
                  className="mt-1.5 h-6 text-xs"
                  onClick={(e) => {
                    e.stopPropagation();
                    rollback.mutate({
                      promptId,
                      content: version.content,
                    });
                  }}
                  disabled={rollback.isPending}
                >
                  <RotateCcw className="size-3" />
                  Rollback
                </Button>
              )}
            </button>
          ))}
        </div>
      </ScrollArea>

      <VersionDiffView
        versions={versions}
        open={diffOpen}
        onOpenChange={setDiffOpen}
      />
    </div>
  );
}
