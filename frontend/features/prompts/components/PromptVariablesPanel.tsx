"use client";

import { useMemo } from "react";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Variable } from "lucide-react";

interface PromptVariablesPanelProps {
  content: string;
}

/**
 * Extracts {{variable}} patterns from prompt text and lists them.
 */
export function PromptVariablesPanel({ content }: PromptVariablesPanelProps) {
  const variables = useMemo(() => {
    const regex = /\{\{(\w+)\}\}/g;
    const found = new Set<string>();
    let match: RegExpExecArray | null;
    while ((match = regex.exec(content)) !== null) {
      found.add(match[1]);
    }
    return Array.from(found);
  }, [content]);

  if (variables.length === 0) {
    return (
      <Card className="p-3">
        <div className="flex items-center gap-2 text-xs text-muted-foreground">
          <Variable className="size-3.5" />
          No template variables detected. Use{" "}
          <code className="rounded bg-muted px-1">{"{{variable_name}}"}</code>{" "}
          to add variables.
        </div>
      </Card>
    );
  }

  return (
    <Card className="p-3 space-y-2">
      <h4 className="text-xs font-medium flex items-center gap-1.5">
        <Variable className="size-3.5" />
        Detected Variables
      </h4>
      <div className="flex flex-wrap gap-1.5">
        {variables.map((v) => (
          <Badge key={v} variant="secondary" className="font-mono text-xs">
            {`{{${v}}}`}
          </Badge>
        ))}
      </div>
      <p className="text-xs text-muted-foreground">
        These will be replaced with actual values at runtime.
      </p>
    </Card>
  );
}
