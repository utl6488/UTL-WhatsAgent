"use client";

import { Switch } from "@/components/ui/switch";
import { Label } from "@/components/ui/label";
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import { InfoIcon } from "lucide-react";
import type { Guardrail } from "../types";

const DEFAULT_GUARDRAILS: Guardrail[] = [
  {
    id: "content_filter",
    name: "Content Filter",
    description:
      "Block responses containing harmful, offensive, or inappropriate content",
    enabled: true,
  },
  {
    id: "pii_detection",
    name: "PII Detection",
    description:
      "Detect and redact personally identifiable information from responses",
    enabled: true,
  },
  {
    id: "hallucination_check",
    name: "Hallucination Check",
    description:
      "Flag responses that may contain unverified or fabricated information",
    enabled: false,
  },
  {
    id: "response_length_limit",
    name: "Response Length Limit",
    description:
      "Enforce maximum response length to prevent overly verbose replies",
    enabled: false,
  },
];

interface GuardrailsPanelProps {
  guardrails?: Guardrail[];
  onChange: (guardrails: Guardrail[]) => void;
}

export function GuardrailsPanel({
  guardrails,
  onChange,
}: GuardrailsPanelProps) {
  const currentGuardrails = guardrails ?? DEFAULT_GUARDRAILS;

  function handleToggle(guardrailId: string, enabled: boolean) {
    const updated = currentGuardrails.map((g) =>
      g.id === guardrailId ? { ...g, enabled } : g
    );
    onChange(updated);
  }

  return (
    <div className="space-y-2">
      <label className="text-sm font-medium">Guardrails</label>
      <div className="space-y-3">
        {currentGuardrails.map((guardrail) => (
          <div
            key={guardrail.id}
            className="flex items-center justify-between rounded-lg border p-3"
          >
            <div className="flex items-center gap-2">
              <div className="space-y-0.5">
                <Label
                  htmlFor={`guardrail-${guardrail.id}`}
                  className="text-sm font-medium"
                >
                  {guardrail.name}
                </Label>
              </div>
              <Tooltip>
                <TooltipTrigger
                  render={
                    <button
                      type="button"
                      className="inline-flex text-muted-foreground hover:text-foreground"
                      aria-label={`Info about ${guardrail.name}`}
                    />
                  }
                >
                  <InfoIcon className="size-3.5" />
                </TooltipTrigger>
                <TooltipContent>{guardrail.description}</TooltipContent>
              </Tooltip>
            </div>
            <Switch
              id={`guardrail-${guardrail.id}`}
              checked={guardrail.enabled}
              onCheckedChange={(checked) =>
                handleToggle(guardrail.id, !!checked)
              }
            />
          </div>
        ))}
      </div>
    </div>
  );
}
