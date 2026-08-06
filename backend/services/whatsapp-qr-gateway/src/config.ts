// QR gateway env schema. Parsed once at boot; all modules receive typed config.

import os from "node:os";

import { z } from "zod";

export const qrGatewayEnvSchema = z.object({
  DATABASE_URL: z
    .string()
    .default("postgresql://utl:utl@localhost:5432/utl"),

  REDIS_URL: z
    .string()
    .default("redis://localhost:6379"),

  RABBITMQ_URL: z
    .string()
    .default("amqp://guest:guest@localhost:5672/"),

  // Must match the Python api's TOKEN_ENCRYPTION_KEY. KEK is SHA-256'd to
  // derive signing (first 16 B) + encryption (last 16 B) sub-keys.
  TOKEN_ENCRYPTION_KEY: z
    .string()
    .default("dev-only-not-secure-please-rotate-in-prod"),

  // Exchange the gateway publishes inbound messages to.
  INBOUND_EXCHANGE: z.string().default("whatsapp.inbound"),

  // Queue the gateway consumes outbound send jobs from.
  OUTBOUND_QUEUE: z.string().default("whatsapp.outbound.qr"),

  // Populated by Kubernetes as the pod name; used for Redis ownership keys.
  POD_HOSTNAME: z.string().default(os.hostname()),

  LOG_LEVEL: z
    .enum(["fatal", "error", "warn", "info", "debug", "trace"])
    .default("info"),

  SERVICE_NAME: z.string().default("whatsapp-qr-gateway"),
});

export type QrGatewayEnv = z.infer<typeof qrGatewayEnvSchema>;

export function parseQrGatewayEnv(env: NodeJS.ProcessEnv): QrGatewayEnv {
  const result = qrGatewayEnvSchema.safeParse(env);
  if (!result.success) {
    throw new Error(
      `Invalid QR gateway configuration: ${result.error.issues
        .map((i) => `${i.path.join(".")}: ${i.message}`)
        .join("; ")}`,
    );
  }
  return result.data;
}
