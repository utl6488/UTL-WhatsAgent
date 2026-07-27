// Production entrypoint. Wires real Postgres + RabbitMQ + Fastify, then listens.

import * as amqp from "amqplib";
import { Pool } from "pg";

import { PgAccountResolver } from "./accountResolver.js";
import { createApp } from "./app.js";
import { parseGatewayEnv } from "./config.js";
import { WebhookIdempotencyLedger } from "./idempotency.js";
import { OutboundConsumer, PgOutboundStore } from "./outboundConsumer.js";
import { AmqpEventPublisher } from "./publisher.js";
import { TokenCipher } from "./tokenCipher.js";
import { HttpWhatsAppSender } from "./whatsappSender.js";

async function main(): Promise<void> {
  const env = parseGatewayEnv(process.env);

  const pool = new Pool({ connectionString: env.DATABASE_URL });
  const connection = await amqp.connect(env.RABBITMQ_URL);
  const { publisher, channel } = await AmqpEventPublisher.setup(connection);

  const app = createApp({
    env,
    publisher,
    idempotency: new WebhookIdempotencyLedger(pool),
    resolver: new PgAccountResolver(pool),
  });

  const outboundEnabled = env.OUTBOUND_CONSUMER_ENABLED === "1" || env.OUTBOUND_CONSUMER_ENABLED === "true";
  let outboundChannel: amqp.Channel | undefined;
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
