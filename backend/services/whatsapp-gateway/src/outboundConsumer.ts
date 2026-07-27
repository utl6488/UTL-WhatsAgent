// Consumer for `whatsapp.outbound` — the queue the AI worker publishes to.
//
// Each message describes a text send: (company_id, whatsapp_account_id, conversation_id,
// message_id, to, content_type, text). We hand it to a WhatsAppSender, then update the
// `messages` row with the real wamid and flip status to `sent`. Any thrown error nacks
// the message; the queue's DLX policy owns retry semantics beyond this handler.

import type * as amqp from "amqplib";
import type { Pool } from "pg";

import { WHATSAPP_OUTBOUND_EXCHANGE, WHATSAPP_OUTBOUND_QUEUE } from "@utl/shared-node";
import type { FastifyBaseLogger } from "fastify";

import { WhatsAppSendError, type WhatsAppSender } from "./whatsappSender.js";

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

export interface OutboundStore {
  markSent(messageId: string, wamid: string): Promise<void>;
  markFailed(messageId: string, reason: string): Promise<void>;
}

/** Postgres-backed store: updates `messages.status` + `wamid` on send success. */
export class PgOutboundStore implements OutboundStore {
  constructor(private readonly pool: Pool) {}

  async markSent(messageId: string, wamid: string): Promise<void> {
    await this.pool.query(
      `UPDATE messages
         SET wamid = $2,
             status = 'sent'::message_status,
             sent_at = now()
       WHERE id = $1`,
      [messageId, wamid],
    );
  }

  async markFailed(messageId: string, reason: string): Promise<void> {
    await this.pool.query(
      `UPDATE messages
         SET status = 'failed'::message_status,
             error = jsonb_build_object('reason', $2::text)
       WHERE id = $1`,
      [messageId, reason.slice(0, 2048)],
    );
  }
}

export interface OutboundConsumerDeps {
  sender: WhatsAppSender;
  store: OutboundStore;
  logger: FastifyBaseLogger | Console;
}

export class OutboundConsumer {
  constructor(private readonly deps: OutboundConsumerDeps) {}

  /** Bind the consumer to a live AMQP channel. Idempotent — safe to call once at boot. */
  static async setup(
    channel: amqp.Channel,
    deps: OutboundConsumerDeps,
  ): Promise<OutboundConsumer> {
    await channel.assertExchange(WHATSAPP_OUTBOUND_EXCHANGE, "topic", { durable: true });
    await channel.assertQueue(WHATSAPP_OUTBOUND_QUEUE, { durable: true });
    await channel.bindQueue(WHATSAPP_OUTBOUND_QUEUE, WHATSAPP_OUTBOUND_EXCHANGE, "send.*");

    const consumer = new OutboundConsumer(deps);
    await channel.prefetch(16);
    await channel.consume(
      WHATSAPP_OUTBOUND_QUEUE,
      (msg) => {
        if (!msg) return;
        void (async () => {
          try {
            await consumer.handle(msg.content);
            channel.ack(msg);
          } catch (err) {
            deps.logger.error(
              { err, event: "outbound.consumer.failed" },
              "outbound send failed",
            );
            channel.nack(msg, false, false);
          }
        })();
      },
      { noAck: false },
    );
    return consumer;
  }

  /** Handle a single job. Public so tests can drive it without AMQP. */
  async handle(body: Buffer): Promise<void> {
    const job = this.parse(body);
    if (job.content_type !== "text" || !job.text) {
      // Non-text outbound is not yet supported; mark failed so ops can see it in the log.
      await this.deps.store.markFailed(
        job.message_id,
        `unsupported outbound content_type: ${job.content_type}`,
      );
      return;
    }

    try {
      const result = await this.deps.sender.sendText({
        whatsappAccountId: job.whatsapp_account_id,
        to: job.to,
        text: job.text,
      });
      await this.deps.store.markSent(job.message_id, result.wamid);
    } catch (err) {
      const reason = err instanceof Error ? err.message : String(err);
      await this.deps.store.markFailed(job.message_id, reason);
      // Only permanent errors should stop the retry loop; transient failures re-raise
      // so the AMQP nack (in the boot handler) can trigger a redeliver via DLX.
      if (err instanceof WhatsAppSendError && err.transient) {
        throw err;
      }
    }
  }

  private parse(body: Buffer): OutboundJob {
    let parsed: unknown;
    try {
      parsed = JSON.parse(body.toString("utf8"));
    } catch (err) {
      throw new Error(
        `outbound job body is not valid JSON: ${(err as Error).message ?? "unknown"}`,
      );
    }
    if (
      !parsed ||
      typeof parsed !== "object" ||
      typeof (parsed as OutboundJob).message_id !== "string" ||
      typeof (parsed as OutboundJob).whatsapp_account_id !== "string" ||
      typeof (parsed as OutboundJob).to !== "string"
    ) {
      throw new Error("outbound job payload missing required fields");
    }
    return parsed as OutboundJob;
  }
}
