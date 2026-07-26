"use client";

import { useState, useCallback } from "react";
import dynamic from "next/dynamic";
import { Button } from "@/components/ui/button";
import { Loader2, Save } from "lucide-react";
import { cn } from "@/lib/utils";
import { useCreatePromptVersion } from "../hooks/useCreatePromptVersion";

// Monaco MUST be lazy-loaded — it should NOT be in the initial bundle
const MonacoEditor = dynamic(() => import("@monaco-editor/react"), {
  ssr: false,
  loading: () => (
    <div className="flex h-[500px] items-center justify-center rounded-lg border bg-muted/50">
      <div className="flex items-center gap-2 text-sm text-muted-foreground">
        <Loader2 className="size-4 animate-spin" />
        Loading editor...
      </div>
    </div>
  ),
});

interface PromptEditorProps {
  promptId: string;
  initialContent: string;
  onChange?: (content: string) => void;
}

export function PromptEditor({
  promptId,
  initialContent,
  onChange,
}: PromptEditorProps) {
  const [content, setContent] = useState(initialContent);
  const createVersion = useCreatePromptVersion();

  const isDirty = content !== initialContent;

  const handleChange = useCallback(
    (value: string | undefined) => {
      const newContent = value ?? "";
      setContent(newContent);
      onChange?.(newContent);
    },
    [onChange]
  );

  const handleSave = useCallback(() => {
    if (!isDirty) return;
    createVersion.mutate({ promptId, content });
  }, [promptId, content, isDirty, createVersion]);

  return (
    <div className="flex flex-col gap-3">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <span className="text-sm font-medium">Prompt Content</span>
          {isDirty && (
            <span
              className={cn(
                "rounded-full px-2 py-0.5 text-xs",
                "bg-amber-100 text-amber-800 dark:bg-amber-950/30 dark:text-amber-200"
              )}
            >
              Unsaved
            </span>
          )}
        </div>
        <Button
          size="sm"
          onClick={handleSave}
          disabled={!isDirty || createVersion.isPending}
        >
          {createVersion.isPending ? (
            <Loader2 className="size-4 animate-spin" />
          ) : (
            <Save className="size-4" />
          )}
          Save Version
        </Button>
      </div>

      <div className="overflow-hidden rounded-lg border">
        <MonacoEditor
          height="500px"
          language="markdown"
          theme="vs-dark"
          value={content}
          onChange={handleChange}
          options={{
            minimap: { enabled: false },
            fontSize: 14,
            lineNumbers: "on",
            wordWrap: "on",
            scrollBeyondLastLine: false,
            padding: { top: 12, bottom: 12 },
            renderWhitespace: "selection",
            bracketPairColorization: { enabled: true },
          }}
        />
      </div>
    </div>
  );
}
