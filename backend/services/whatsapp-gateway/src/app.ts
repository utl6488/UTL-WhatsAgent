// Fastify factory. Creates and configures the app but does NOT listen — main.ts
// (production) and tests wire the lifecycle themselves.

import { trace } from "@opentelemetry/api";
import Fastify, { type FastifyInstance } from "fastify";

import type { PgAccountResolver } from "./accountResolver.js";
import type { GatewayEnv } from "./config.js";
import type { WebhookIdempotencyLedger } from "./idempotency.js";
import type { EventPublisher } from "./publisher.js";
import { registerWebhookRoutes } from "./routes/webhook.js";

/** Pino mixin: attach current OTel span ids so Node logs match Python. */
function otelLogMixin(): { trace_id: string | null; span_id: string | null } {
  const span = trace.getActiveSpan();
  const ctx = span?.spanContext();
  if (!ctx || ctx.traceId === "00000000000000000000000000000000") {
    return { trace_id: null, span_id: null };
  }
  return { trace_id: ctx.traceId, span_id: ctx.spanId };
}

export interface AppDeps {
  env: GatewayEnv;
  publisher: EventPublisher;
  idempotency: WebhookIdempotencyLedger;
  resolver: PgAccountResolver;
}

export function createApp(deps: AppDeps): FastifyInstance {
  const { env } = deps;
  const pretty = env.LOG_PRETTY === "1" || env.LOG_PRETTY === "true";
  const app = Fastify({
    bodyLimit: env.WEBHOOK_MAX_BODY_BYTES,
    // Let Fastify construct pino itself — passing a pre-built pino instance drags in a
    // stricter Logger type that clashes with FastifyBaseLogger. The output format is
    // identical since our shared logger config just wraps pino defaults.
    logger: {
      level: env.LOG_LEVEL,
      base: { service: env.SERVICE_NAME },
      // Phase 13: fold trace_id/span_id into every log record. Fastify calls the
      // mixin for each log call, so the active span at emit-time is captured.
      mixin: otelLogMixin,
      ...(pretty
        ? { transport: { target: "pino-pretty", options: { singleLine: true } } }
        : {}),
    },
    disableRequestLogging: false,
    trustProxy: true,
  });

  // Meta signs the raw bytes. Fastify's default JSON parser consumes the buffer, so we
  // register our own parser that stashes the raw body on the request first.
  app.addContentTypeParser<Buffer>(
    "application/json",
    { parseAs: "buffer" },
    (req, body, done) => {
      (req as typeof req & { rawBody: Buffer }).rawBody = body;
      if (body.length === 0) {
        done(null, {});
        return;
      }
      try {
        done(null, JSON.parse(body.toString("utf8")));
      } catch (err) {
        done(err as Error, undefined);
      }
    },
  );

  app.get("/healthz", async () => ({ status: "ok" }));
  app.get("/readyz", async () => ({ status: "ready" }));

  void app.register(async (instance) => {
    await registerWebhookRoutes(instance, {
      appSecret: env.META_APP_SECRET,
      publisher: deps.publisher,
      idempotency: deps.idempotency,
      resolver: deps.resolver,
    });
  });

  return app;
}
