// Production entrypoint. Wires real Postgres + RabbitMQ + Fastify, then listens.
//
// IMPORTANT: OTel must bootstrap BEFORE we import anything that pulls in
// fastify/amqplib/pg — otherwise the auto-instrumentation shims can't patch
// those modules on load. ESM hoists static imports, so we do this in two phases:
//   1. Synchronously import config + telemetry and call `startOtel`.
//   2. Dynamically-import the rest of the app.

import { parseGatewayEnv } from "./config.js";
import { startOtel } from "./telemetry/otel.js";

const env = parseGatewayEnv(process.env);
startOtel({
  serviceName: env.OTEL_SERVICE_NAME ?? env.SERVICE_NAME,
  environment: env.APP_ENV,
  otlpEndpoint: env.OTEL_EXPORTER_OTLP_ENDPOINT,
  enabled: env.ENABLE_OTEL === "1" || env.ENABLE_OTEL === "true",
});

// Deferred imports — auto-instrumentations attach when these modules load.
const amqp = await import("amqplib");
const { Pool } = await import("pg");

const { PgAccountResolver } = await import("./accountResolver.js");
const { createApp } = await import("./app.js");
const { WebhookIdempotencyLedger } = await import("./idempotency.js");
const { OutboundConsumer, PgOutboundStore } = await import("./outboundConsumer.js");
const { AmqpEventPublisher } = await import("./publisher.js");
const { registerMetricsRoute } = await import("./telemetry/metrics.js");
const { TokenCipher } = await import("./tokenCipher.js");
const { HttpWhatsAppSender } = await import("./whatsappSender.js");

async function main(): Promise<void> {
  const pool = new Pool({ connectionString: env.DATABASE_URL });
  const connection = await amqp.connect(env.RABBITMQ_URL);
  const { publisher, channel } = await AmqpEventPublisher.setup(connection);

  const app = createApp({
    env,
    publisher,
    idempotency: new WebhookIdempotencyLedger(pool),
    resolver: new PgAccountResolver(pool),
  });

  const metricsEnabled = env.ENABLE_METRICS === "1" || env.ENABLE_METRICS === "true";
  if (metricsEnabled) {
    await registerMetricsRoute(app);
    app.log.info({ event: "metrics.route.ready" }, "/metrics route mounted");
  }

  const outboundEnabled = env.OUTBOUND_CONSUMER_ENABLED === "1" || env.OUTBOUND_CONSUMER_ENABLED === "true";
  let outboundChannel: import("amqplib").Channel | undefined;
  if (outboundEnabled) {
    outboundChannel = await connection.createChannel();
    const cipher = new TokenCipher(env.TOKEN_ENCRYPTION_KEY);
    const sender = new HttpWhatsAppSender(pool, cipher, {
      baseUrl: env.META_GRAPH_BASE_URL,
      apiVersion: env.META_GRAPH_VERSION,
    });
    const store = new PgOutboundStore(pool);
    await OutboundConsumer.setup(outboundChannel, { sender, store, logger: app.log });
    app.log.info({ event: "outbound.consumer.ready" }, "outbound consumer bound");
  }

  const shutdown = async (signal: string): Promise<void> => {
    app.log.info({ signal }, "shutdown signal received");
    try {
      await app.close();
      if (outboundChannel) await outboundChannel.close();
      await channel.close();
      await connection.close();
      await pool.end();
    } finally {
      process.exit(0);
    }
  };

  process.on("SIGINT", () => void shutdown("SIGINT"));
  process.on("SIGTERM", () => void shutdown("SIGTERM"));

  await app.listen({ host: env.GATEWAY_HOST, port: env.GATEWAY_PORT });
}

main().catch((err) => {
  // eslint-disable-next-line no-console
  console.error({ event: "gateway.boot.failed", err }, "gateway failed to boot");
  process.exit(1);
});
