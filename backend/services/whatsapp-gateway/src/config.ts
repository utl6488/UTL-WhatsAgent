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
