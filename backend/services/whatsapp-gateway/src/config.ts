// Gateway-specific env schema + parser.

import { z } from "zod";

import { sharedEnvSchema } from "@utl/shared-node";

export const gatewayEnvSchema = sharedEnvSchema.extend({
  GATEWAY_HOST: z.string().default("0.0.0.0"),
  GATEWAY_PORT: z.coerce.number().int().min(1).max(65535).default(8080),

  META_APP_SECRET: z.string().min(1),
  META_GRAPH_BASE_URL: z.string().url().default("https://graph.facebook.com"),
  META_GRAPH_VERSION: z.string().default("v20.0"),

  WEBHOOK_MAX_BODY_BYTES: z.coerce
    .number()
    .int()
    .positive()
    .default(1024 * 1024),

  RABBITMQ_URL: z.string().default("amqp://guest:guest@localhost:5672/"),
  DATABASE_URL: z.string().default("postgresql://utl:utl@localhost:5432/utl"),

  // KEK used by the outbound consumer to decrypt the WhatsApp access token before
  // calling Meta Graph. Must match the api's `TOKEN_ENCRYPTION_KEY`.
  TOKEN_ENCRYPTION_KEY: z.string().default("dev-only-not-secure-please-rotate-in-prod"),

  // Turn the outbound consumer off in the api-only or webhook-only deploys where it
  // isn't wanted. Default on so `make dev` runs both halves.
  OUTBOUND_CONSUMER_ENABLED: z
    .union([z.literal("1"), z.literal("0"), z.literal("true"), z.literal("false")])
    .default("1"),

  // Phase 13 observability toggles. OTel bootstraps the SDK-node with the auto-
  // instrumentations bundle; metrics exposes GET /metrics with prom-client
  // process/gc collectors. Both default off so unit tests + local runs without a
  // collector don't drag in the whole stack.
  ENABLE_OTEL: z
    .union([z.literal("1"), z.literal("0"), z.literal("true"), z.literal("false")])
    .default("0"),
  ENABLE_METRICS: z
    .union([z.literal("1"), z.literal("0"), z.literal("true"), z.literal("false")])
    .default("0"),
  OTEL_EXPORTER_OTLP_ENDPOINT: z.string().default("http://localhost:4318"),
});

export type GatewayEnv = z.infer<typeof gatewayEnvSchema>;

export function parseGatewayEnv(env: NodeJS.ProcessEnv): GatewayEnv {
  const result = gatewayEnvSchema.safeParse(env);
  if (!result.success) {
    throw new Error(
      `Invalid gateway configuration: ${result.error.issues
        .map((i) => `${i.path.join(".")}: ${i.message}`)
        .join("; ")}`,
    );
  }
  return result.data;
}
