// Production entrypoint.
//
// Boot order:
//   1. Parse config + build logger (fail-fast).
//   2. Connect Postgres, Redis, and AMQP.
//   3. Construct AmqpEventPublisher + OutboundConsumer on AMQP channel.
//   4. Construct SessionManager (injected with inboundPublisher).
//   5. Subscribe to qr:control → forward to SessionManager.handleControl.
//   6. Arm SIGTERM handler.

import { existsSync } from "node:fs";

import { parseQrGatewayEnv } from "./config.js";
import { createLogger } from "./logger.js";
import { AmqpEventPublisher } from "./inbound/publisher.js";
import { OutboundConsumer } from "./consumers/outboundConsumer.js";

if (existsSync(".env")) {
  process.loadEnvFile(".env");
}

const env = parseQrGatewayEnv(process.env);
const logger = createLogger(env);

// Deferred imports so no module is loaded before config is validated.
const { Pool } = await import("pg");
const { default: Redis } = await import("ioredis");

const { TokenCipher } = await import("./tokenCipher.js");
const { RedisQrBus } = await import("./pubsub/qrBus.js");
const { SessionManager } = await import("./session/manager.js");

async function main(): Promise<void> {
  const pool = new Pool({ connectionString: env.DATABASE_URL });
  const pubRedis = new Redis(env.REDIS_URL, { lazyConnect: true });
  const subRedis = new Redis(env.REDIS_URL, { lazyConnect: true });

  await Promise.all([pubRedis.connect(), subRedis.connect()]);

  const { default: amqp } = await import("amqplib");
  const amqpConn = await amqp.connect(env.RABBITMQ_URL);

  const { publisher: inboundPublisher, channel: inboundChannel } =
    await AmqpEventPublisher.setup(amqpConn);

  const outboundChannel = await amqpConn.createChannel();

  const cipher = new TokenCipher(env.TOKEN_ENCRYPTION_KEY);
  const qrBus = new RedisQrBus(pubRedis, subRedis);
  const manager = new SessionManager({
    pool,
    redis: pubRedis,
    cipher,
    qrBus,
    podHostname: env.POD_HOSTNAME,
    logger,
    inboundPublisher,
  });

  const { OutboundLimiter } = await import("./antiban/limiter.js");
  const limiter = new OutboundLimiter(pubRedis);

  await OutboundConsumer.setup(outboundChannel, {
    sessionManager: manager,
    pool,
    redis: pubRedis,
    podHostname: env.POD_HOSTNAME,
    logger,
    limiter,
    presenceSimulation: true,
  });

  void inboundChannel; // Channel is kept alive for the lifetime of the process.

  // Pod liveness heartbeat: refresh a per-pod Redis key every 10s so the api's
  // /admin/system/health can enumerate live gateway pods without SSH'ing in.
  const heartbeatKey = `qr:gateway:${env.POD_HOSTNAME}`;
  const heartbeatTimer = setInterval(() => {
    void pubRedis.set(heartbeatKey, new Date().toISOString(), "EX", 30);
  }, 10_000);
  await pubRedis.set(heartbeatKey, new Date().toISOString(), "EX", 30);

  const unsubscribeControl = qrBus.subscribeControl((cmd) => {
    void manager.handleControl(cmd).catch((err: unknown) => {
      logger.error(
        { event: "control.dispatch.error", err, cmd },
        "error handling control command",
      );
    });
  });

  logger.info(
    { event: "gateway.ready", podHostname: env.POD_HOSTNAME },
    "whatsapp-qr-gateway ready",
  );

  const shutdown = async (signal: string): Promise<void> => {
    logger.info({ signal }, "shutdown signal received");
    clearInterval(heartbeatTimer);
    try {
      await pubRedis.del(heartbeatKey);
      await unsubscribeControl();
      await manager.stopAll();
      await amqpConn.close();
      await pubRedis.quit();
      await subRedis.quit();
      await pool.end();
    } finally {
      process.exit(0);
    }
  };

  process.on("SIGTERM", () => void shutdown("SIGTERM"));
  process.on("SIGINT", () => void shutdown("SIGINT"));
}

main().catch((err: unknown) => {
  // eslint-disable-next-line no-console
  console.error({ event: "gateway.boot.failed", err }, "whatsapp-qr-gateway failed to boot");
  process.exit(1);
});
