// Env-driven configuration schema for Node services.
//
// Zod is our validation layer: services import `buildGatewayConfig(process.env)`
// at boot, and get a strictly-typed, defaulted config or a startup-time error.

import { z } from "zod";

export const sharedEnvSchema = z.object({
  APP_ENV: z.enum(["local", "dev", "staging", "prod", "test"]).default("local"),
  SERVICE_NAME: z.string().default("utl-whatsapp-gateway"),
  LOG_LEVEL: z
    .enum(["fatal", "error", "warn", "info", "debug", "trace"])
    .default("info"),
  LOG_PRETTY: z
    .union([z.literal("1"), z.literal("0"), z.literal("true"), z.literal("false")])
    .optional(),
  OTEL_EXPORTER_OTLP_ENDPOINT: z.string().url().optional(),
  OTEL_SERVICE_NAME: z.string().optional(),
});

export type SharedEnv = z.infer<typeof sharedEnvSchema>;

/** Coerce truthy env booleans (`1`, `true`, `yes`) into an actual boolean. */
export function envBool(value: string | undefined, defaultValue = false): boolean {
  if (value === undefined) return defaultValue;
  return ["1", "true", "yes", "on"].includes(value.toLowerCase());
}

/** Parse a shared env block. Throws with a formatted message on failure. */
export function parseSharedEnv(env: NodeJS.ProcessEnv): SharedEnv {
  const result = sharedEnvSchema.safeParse(env);
  if (!result.success) {
    throw new Error(
      `Invalid environment configuration: ${result.error.issues
        .map((i) => `${i.path.join(".")}: ${i.message}`)
        .join("; ")}`,
    );
  }
  return result.data;
}
