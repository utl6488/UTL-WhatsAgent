"use client";

import { useState, useCallback } from "react";
import { PageHeader } from "@/components/layout/PageHeader";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Loader2, Save } from "lucide-react";
import { cn } from "@/lib/utils";
import { ModelSelector } from "./ModelSelector";
import { TemperatureSlider } from "./TemperatureSlider";
import { ToolToggleList } from "./ToolToggleList";
import { GuardrailsPanel } from "./GuardrailsPanel";
import { FallbackBehaviorForm } from "./FallbackBehaviorForm";
import { TestSandbox } from "./TestSandbox";
import { useAiSettings } from "../hooks/useAiSettings";
import { useUpdateAiSettings } from "../hooks/useUpdateAiSettings";
import { useToastErrors } from "@/hooks/useToastErrors";
import type { AiTool, Guardrail, FallbackBehavior } from "../types";

const DEFAULT_SETTINGS = {
  model: "gpt-4o-mini",
  temperature: 0.7,
  tools: [] as AiTool[],
  guardrails: [] as Guardrail[],
  fallbackBehavior: {
    action: "handoff_to_agent" as const,
    maxRetries: 2,
    fallbackMessage:
      "I'm sorry, I couldn't find an answer to your question. Let me connect you with a human agent who can help.",
  },
};

export function AiSettingsPageClient() {
  const { data, isLoading, error } = useAiSettings();
  const updateMutation = useUpdateAiSettings();
  useToastErrors(error, "Failed to load AI settings");

  const settings = data?.data ?? DEFAULT_SETTINGS;

  const [model, setModel] = useState(settings.model);
  const [temperature, setTemperature] = useState(settings.temperature);
  const [tools, setTools] = useState<AiTool[]>(settings.tools);
  const [guardrails, setGuardrails] = useState<Guardrail[]>(
    settings.guardrails
  );
  const [fallbackBehavior, setFallbackBehavior] = useState<FallbackBehavior>(
    settings.fallbackBehavior
  );

  // Track dirty state
  const isDirty =
    model !== settings.model ||
    temperature !== settings.temperature ||
    JSON.stringify(tools) !== JSON.stringify(settings.tools) ||
    JSON.stringify(guardrails) !== JSON.stringify(settings.guardrails) ||
    JSON.stringify(fallbackBehavior) !==
      JSON.stringify(settings.fallbackBehavior);

  const handleSave = useCallback(() => {
    updateMutation.mutate({
      model,
      temperature,
      tools,
      guardrails,
      fallbackBehavior,
    });
  }, [model, temperature, tools, guardrails, fallbackBehavior, updateMutation]);

  if (isLoading) {
    return (
      <div className="space-y-6">
        <PageHeader title="AI Settings" />
        <div className="flex items-center justify-center py-12">
          <Loader2 className="size-6 animate-spin text-muted-foreground" />
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="AI Settings"
        description="Configure your AI agent's behavior, model, and safety settings"
        actions={
          <Button
            onClick={handleSave}
            disabled={!isDirty || updateMutation.isPending}
          >
            {updateMutation.isPending ? (
              <Loader2 className="size-4 animate-spin" />
            ) : (
              <Save className="size-4" />
            )}
            Save Changes
          </Button>
        }
      />

      {/* Unsaved changes banner */}
      {isDirty && (
        <div
          className={cn(
            "rounded-lg border border-amber-200 bg-amber-50 px-4 py-2 text-sm text-amber-800",
            "dark:border-amber-800/50 dark:bg-amber-950/20 dark:text-amber-200"
          )}
        >
          You have unsaved changes.
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        {/* Left column */}
        <div className="space-y-6">
          <Card className="p-4 space-y-6">
            <ModelSelector value={model} onChange={setModel} />
            <TemperatureSlider value={temperature} onChange={setTemperature} />
          </Card>

          <Card className="p-4">
            <ToolToggleList tools={tools} onChange={setTools} />
          </Card>
        </div>

        {/* Right column */}
        <div className="space-y-6">
          <Card className="p-4">
            <GuardrailsPanel guardrails={guardrails} onChange={setGuardrails} />
          </Card>

          <Card className="p-4">
            <FallbackBehaviorForm
              value={fallbackBehavior}
              onChange={setFallbackBehavior}
            />
          </Card>
        </div>
      </div>

      {/* Test Sandbox - full width */}
      <TestSandbox />
    </div>
  );
}
