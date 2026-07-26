"use client";

import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { AlertTriangle, Loader2 } from "lucide-react";
import { usePublishPrompt } from "../hooks/usePublishPrompt";
import type { PromptVersion } from "../types";

interface PublishDialogProps {
  promptId: string;
  version: PromptVersion | null;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

export function PublishDialog({
  promptId,
  version,
  open,
  onOpenChange,
}: PublishDialogProps) {
  const publish = usePublishPrompt();

  function handlePublish() {
    if (!version) return;
    publish.mutate(
      { promptId, versionId: version.id },
      {
        onSuccess: () => onOpenChange(false),
      }
    );
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Publish Prompt Version</DialogTitle>
          <DialogDescription>
            You are about to publish version{" "}
            <strong>v{version?.version}</strong> to production.
          </DialogDescription>
        </DialogHeader>

        <div className="flex items-start gap-3 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800 dark:border-amber-800/50 dark:bg-amber-950/20 dark:text-amber-200">
          <AlertTriangle className="mt-0.5 size-4 shrink-0" />
          <div>
            <p className="font-medium">Production Impact Warning</p>
            <p className="mt-0.5 text-xs">
              This will update the live AI agent&apos;s system prompt. All new
              conversations will use this version immediately.
            </p>
          </div>
        </div>

        <DialogFooter>
          <Button
            variant="outline"
            onClick={() => onOpenChange(false)}
            disabled={publish.isPending}
          >
            Cancel
          </Button>
          <Button onClick={handlePublish} disabled={publish.isPending}>
            {publish.isPending && (
              <Loader2 className="size-4 animate-spin" />
            )}
            Confirm Publish
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
