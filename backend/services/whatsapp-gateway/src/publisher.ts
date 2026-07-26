// AMQP publisher for normalized inbound events.
//
// One channel per publisher instance, wrapped in a thin interface so tests can swap
// in a fake. Publishes go to `whatsapp.inbound` (topic) with routing keys documented
// in @utl/shared-node/messaging.

import type * as amqp from "amqplib";

import {
  type CanonicalHeaders,
  type InboundMessageEnvelope,
  type StatusUpdate,
  SCHEMA_VERSION,
  WHATSAPP_INBOUND_EXCHANGE,
  inboundMessageRoutingKey,
  inboundStatusRoutingKey,
} from "@utl/shared-node";

export interface EventPublisher {
  publishMessage(envelope: InboundMessageEnvelope, correlationId: string): Promise<void>;
  publishStatus(update: StatusUpdate, correlationId: string): Promise<void>;
}

export class AmqpEventPublisher implements EventPublisher {
  constructor(private readonly channel: amqp.ConfirmChannel) {}

  static async setup(
    connection: amqp.ChannelModel,
  ): Promise<{ publisher: AmqpEventPublisher; channel: amqp.ConfirmChannel }> {
    const channel = await connection.createConfirmChannel();
    await channel.assertExchange(WHATSAPP_INBOUND_EXCHANGE, "topic", { durable: true });
    return { publisher: new AmqpEventPublisher(channel), channel };
  }

  publishMessage(envelope: InboundMessageEnvelope, correlationId: string): Promise<void> {
    const headers: CanonicalHeaders = {
      company_id: envelope.company_id,
      schema_version: SCHEMA_VERSION,
      source: "meta",
    };
    return this.publish(
      inboundMessageRoutingKey(envelope.company_id, envelope.message.type),
      envelope,
      {
        messageId: envelope.message.wamid,
        correlationId,
        headers,
      },
    );
  }

  publishStatus(update: StatusUpdate, correlationId: string): Promise<void> {
    const headers: CanonicalHeaders = {
      company_id: update.company_id,
      schema_version: SCHEMA_VERSION,
      source: "meta",
    };
    return this.publish(inboundStatusRoutingKey(update.company_id), update, {
      messageId: update.wamid,
      correlationId,
      headers,
    });
  }

  private publish(
    routingKey: string,
    body: unknown,
    opts: {
      messageId: string;
      correlationId: string;
      headers: CanonicalHeaders;
    },
  ): Promise<void> {
    return new Promise((resolve, reject) => {
      this.channel.publish(
        WHATSAPP_INBOUND_EXCHANGE,
        routingKey,
        Buffer.from(JSON.stringify(body), "utf8"),
        {
          persistent: true,
          contentType: "application/json",
          messageId: opts.messageId,
          correlationId: opts.correlationId,
          headers: { ...opts.headers },
          appId: "utl-whatsapp-gateway",
        },
        (err) => (err ? reject(err) : resolve()),
      );
    });
  }
}

/** In-memory publisher for tests. Records every publish for later assertion. */
export class InMemoryEventPublisher implements EventPublisher {
  readonly messages: Array<{
    routingKey: string;
    envelope: InboundMessageEnvelope;
    correlationId: string;
  }> = [];
  readonly statuses: Array<{
    routingKey: string;
    update: StatusUpdate;
    correlationId: string;
  }> = [];

  async publishMessage(envelope: InboundMessageEnvelope, correlationId: string): Promise<void> {
    this.messages.push({
      routingKey: inboundMessageRoutingKey(envelope.company_id, envelope.message.type),
      envelope,
      correlationId,
    });
  }

  async publishStatus(update: StatusUpdate, correlationId: string): Promise<void> {
    this.statuses.push({
      routingKey: inboundStatusRoutingKey(update.company_id),
      update,
      correlationId,
    });
  }
}
