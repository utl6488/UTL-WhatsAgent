// QR-channel outbound consumer.
//
// Mirrors the Cloud API gateway's OutboundConsumer. Consumes from
// `whatsapp.outbound.qr`, checks Redis pod ownership, then uses the Baileys
// socket to send the message and updates the `messages` row.

import type * as amqp from "amqplib";
import type { Pool } from "pg";

import {
  WHATSAPP_OUTBOUND_EXCHANGE,
  WHATSAPP_OUTBOUND_QR_QUEUE,
  WHATSAPP_OUTBOUND_QR_PATTERN,
} from "@utl/shared-node";

import type { Logger } from "../logger.js";
import type { SessionManager } from "../session/manager.js";
import type Redis from "ioredis";
import {
  OutboundLimiter,
  daysSince,
  simulatePresence,
} from "../antiban/limiter.js";

export interface OutboundJob {
  schema_version: string;
  company_id: string;
  whatsapp_account_id: string;
  conversation_id: string;
  message_id: string;
  to: string;
  content_type: string;
  text: string | null;
}

export interface OutboundConsumerDeps {
  sessionManager: SessionManager;
  pool: Pool;
  redis: Redis;
  podHostname: string;
  logger: Logger;
  limiter?: OutboundLimiter;
  /** Off in tests; on in prod. */
  presenceSimulation?: boolean;
}

function ownerKey(accountId: string): string {
  return `qr:owner:${accountId}`;
}

export class OutboundConsumer {
  constructor(private readonly deps: OutboundConsumerDeps) {}

  /** Bind the consumer to a live AMQP channel. Safe to call once at boot. */
  static async setup(
    channel: amqp.Channel,
    deps: OutboundConsumerDeps,
  ): Promise<OutboundConsumer> {
    await channel.assertExchange(WHATSAPP_OUTBOUND_EXCHANGE, "topic", { durable: true });
    await channel.assertQueue(WHATSAPP_OUTBOUND_QR_QUEUE, { durable: true });
    await channel.bindQueue(
      WHATSAPP_OUTBOUND_QR_QUEUE,
      WHATSAPP_OUTBOUND_EXCHANGE,
      WHATSAPP_OUTBOUND_QR_PATTERN,
    );

    const consumer = new OutboundConsumer(deps);
    await channel.prefetch(16);
    await channel.consume(
      WHATSAPP_OUTBOUND_QR_QUEUE,
      (msg) => {
        if (!msg) return;
        void (async () => {
          try {
            const requeue = await consumer.handle(msg.content);
            if (requeue) {
              channel.nack(msg, false, true);
            } else {
              channel.ack(msg);
            }
          } catch (err) {
            deps.logger.error(
              { err, event: "outbound.qr.consumer.failed" },
              "QR outbound send failed",
            );
            channel.nack(msg, false, false);
          }
        })();
      },
      { noAck: false },
    );
    return consumer;
  }

  /**
   * Handle a single job. Returns true if the message should be requeued
   * (pod does not own this account). Public so tests can drive it without AMQP.
   */
  async handle(body: Buffer): Promise<boolean> {
    const job = this.parse(body);
    const { sessionManager, pool, redis, podHostname, logger } = this.deps;

    if (job.content_type !== "text" || !job.text) {
      await markFailed(pool, job.message_id, "content_type_unsupported");
      return false;
    }

    // Check pod ownership via Redis.
    const owner = await redis.get(ownerKey(job.whatsapp_account_id));
    if (!owner || owner !== podHostname) {
      logger.info(
        {
          event: "outbound.qr.requeue",
          accountId: job.whatsapp_account_id,
          owner,
          podHostname,
        },
        "this pod does not own account — requeueing",
      );
      return true; // Signal caller to NACK with requeue=true.
    }

    const sock = sessionManager.getSocket(job.whatsapp_account_id);
    if (!sock) {
      await markFailed(pool, job.message_id, "session_not_found");
      return false;
    }

    // Anti-ban gate: warmup daily cap + per-second cap. Pull qr_paired_at
    // straight from Postgres so we don't need the API layer to inject it.
    if (this.deps.limiter) {
      const row = await pool.query<{ qr_paired_at: Date | null }>(
        `SELECT qr_paired_at FROM whatsapp_accounts WHERE id = $1`,
        [job.whatsapp_account_id],
      );
      const pairedAt = row.rows[0]?.qr_paired_at ?? null;
      const decision = await this.deps.limiter.reserve({
        accountId: job.whatsapp_account_id,
        daysSincePaired: daysSince(pairedAt),
      });
      if (!decision.allowed) {
        logger.warn(
          {
            event: "outbound.qr.rate_limited",
            reason: decision.reason,
            dailyCount: decision.dailyCount,
            dailyCap: decision.dailyCap,
            accountId: job.whatsapp_account_id,
          },
          "outbound denied by anti-ban limiter",
        );
        // Requeue so the message retries after the second/day window rolls.
        return true;
      }
    }

    const toJid = `${job.to}@s.whatsapp.net`;

    if (this.deps.presenceSimulation) {
      await simulatePresence((state) => sock.sendPresenceUpdate(state, toJid));
    }

    try {
      const result = await sock.sendMessage(toJid, { text: job.text });
      const wamid = result?.key?.id ?? job.message_id;

      await pool.query(
        `UPDATE messages
           SET wamid     = $2,
               status    = 'sent'::message_status,
               sent_at   = now()
         WHERE id = $1`,
        [job.message_id, wamid],
      );
    } catch (err) {
      const reason = err instanceof Error ? err.message : String(err);
      logger.error(
        { err, event: "outbound.qr.send_failed", messageId: job.message_id },
        "baileys sendMessage failed",
      );
      await markFailed(pool, job.message_id, reason);
      throw err; // Re-raise so caller NACKs without requeue (DLX owns retries).
    }

    return false;
  }

  private parse(body: Buffer): OutboundJob {
    let parsed: unknown;
    try {
      parsed = JSON.parse(body.toString("utf8"));
    } catch (err) {
      throw new Error(
        `QR outbound job body is not valid JSON: ${(err as Error).message ?? "unknown"}`,
      );
    }
    if (
      !parsed ||
      typeof parsed !== "object" ||
      typeof (parsed as OutboundJob).message_id !== "string" ||
      typeof (parsed as OutboundJob).whatsapp_account_id !== "string" ||
      typeof (parsed as OutboundJob).to !== "string"
    ) {
      throw new Error("QR outbound job payload missing required fields");
    }
    return parsed as OutboundJob;
  }
}

async function markFailed(pool: Pool, messageId: string, reason: string): Promise<void> {
  await pool.query(
    `UPDATE messages
       SET status = 'failed'::message_status,
           error  = jsonb_build_object('reason', $2::text)
     WHERE id = $1`,
    [messageId, reason.slice(0, 2048)],
  );
}
