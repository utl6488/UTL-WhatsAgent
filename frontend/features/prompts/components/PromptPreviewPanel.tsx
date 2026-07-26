"use client";

import { useMemo } from "react";
import { Card } from "@/components/ui/card";
import { Eye } from "lucide-react";

// Default placeholder values for common variables
const PLACEHOLDER_VALUES: Record<string, string> = {
  company_name: "Acme Corp",
  agent_name: "Support Bot",
  customer_name: "John Doe",
  language: "English",
  tone: "professional and friendly",
  context: "[relevant knowledge base content]",
  current_date: new Date().toLocaleDateString(),
  product_name: "WhatsAgent Pro",
};

interface PromptPreviewPanelProps {
  content: string;
}

/**
 * Shows the prompt with variables replaced by placeholder values.
 * Read-only preview of what the AI will see.
 */
export function PromptPreviewPanel({ content }: PromptPreviewPanelProps) {
  const preview = useMemo(() => {
    return content.replace(/\{\{(\w+)\}\}/g, (_match, varName: string) => {
      return (
        PLACEHOLDER_VALUES[varName] ??
        `[${varName.replace(/_/g, " ")}]`
      );
    });
  }, [content]);

  return (
    <Card className="p-3 space-y-2">
      <h4 className="text-xs font-medium flex items-center gap-1.5">
        <Eye className="size-3.5" />
        Preview (with placeholder values)
      </h4>
      <div className="rounded-md border bg-muted/30 p-3 text-xs whitespace-pre-wrap leading-relaxed max-h-[300px] overflow-y-auto">
        {preview || (
          <span className="text-muted-foreground italic">
            Start typing in the editor to see a preview...
          </span>
        )}
      </div>
    </Card>
  );
}
