"use client";

import { Switch } from "@/components/ui/switch";
import { Label } from "@/components/ui/label";
import type { AiTool } from "../types";

const DEFAULT_TOOLS: AiTool[] = [
  {
    id: "web_search",
    name: "Web Search",
    description: "Allow the AI to search the web for current information",
    enabled: true,
  },
  {
    id: "knowledge_base",
    name: "Knowledge Base",
    description: "Access your uploaded documents and FAQs",
    enabled: true,
  },
  {
    id: "calculator",
    name: "Calculator",
    description: "Perform mathematical calculations",
    enabled: false,
  },
  {
    id: "code_interpreter",
    name: "Code Interpreter",
    description: "Execute code snippets for data analysis",
    enabled: false,
  },
];

interface ToolToggleListProps {
  tools?: AiTool[];
  onChange: (tools: AiTool[]) => void;
}

export function ToolToggleList({ tools, onChange }: ToolToggleListProps) {
  const currentTools = tools ?? DEFAULT_TOOLS;

  function handleToggle(toolId: string, enabled: boolean) {
    const updated = currentTools.map((t) =>
      t.id === toolId ? { ...t, enabled } : t
    );
    onChange(updated);
  }

  return (
    <div className="space-y-2">
      <label className="text-sm font-medium">AI Tools</label>
      <div className="space-y-3">
        {currentTools.map((tool) => (
          <div
            key={tool.id}
            className="flex items-center justify-between rounded-lg border p-3"
          >
            <div className="space-y-0.5">
              <Label htmlFor={`tool-${tool.id}`} className="text-sm font-medium">
                {tool.name}
              </Label>
              <p className="text-xs text-muted-foreground">
                {tool.description}
              </p>
            </div>
            <Switch
              id={`tool-${tool.id}`}
              checked={tool.enabled}
              onCheckedChange={(checked) => handleToggle(tool.id, !!checked)}
            />
          </div>
        ))}
      </div>
    </div>
  );
}
