export interface AiSettings {
  model: string;
  temperature: number;
  tools: AiTool[];
  guardrails: Guardrail[];
  fallbackBehavior: FallbackBehavior;
}

export interface AiTool {
  id: string;
  name: string;
  description: string;
  enabled: boolean;
}

export interface Guardrail {
  id: string;
  name: string;
  description: string;
  enabled: boolean;
}

export interface FallbackBehavior {
  action: "handoff_to_agent" | "generic_message" | "retry";
  maxRetries: number;
  fallbackMessage: string;
}

export interface AiSettingsResponse {
  data: AiSettings;
}
