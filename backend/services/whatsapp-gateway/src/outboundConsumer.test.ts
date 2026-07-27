import { describe, expect, it } from "vitest";

import { OutboundConsumer, type OutboundStore } from "./outboundConsumer.js";
import { InMemoryWhatsAppSender, WhatsAppSendError, type WhatsAppSender } from "./whatsappSender.js";

class FakeStore implements OutboundStore {
  readonly sent: Array<{ messageId: string; wamid: string }> = [];
  readonly failed: Array<{ messageId: string; reason: string }> = [];

  async markSent(messageId: string, wamid: string): Promise<void> {
    this.sent.push({ messageId, wamid });
  }

  async markFailed(messageId: string, reason: string): Promise<void> {
    this.failed.push({ messageId, reason });
  }
}

function buildJob(overrides: Partial<Record<string, unknown>> = {}): Buffer {
  const job = {
    schema_version: "1.0.0",
    company_id: "00000000-0000-0000-0000-000000000000",
    whatsapp_account_id: "11111111-1111-1111-1111-111111111111",
    conversation_id: "22222222-2222-2222-2222-222222222222",
    message_id: "33333333-3333-3333-3333-333333333333",
    to: "15555550100",
    content_type: "text",
    text: "hello from ai",
    ...overrides,
  };
  return Buffer.from(JSON.stringify(job), "utf8");
}

describe("OutboundConsumer.handle", () => {
  it("sends the text and marks the row as sent with the returned wamid", async () => {
    const sender = new InMemoryWhatsAppSender();
    const store = new FakeStore();
    const consumer = new OutboundConsumer({ sender, store, logger: console });

    await consumer.handle(buildJob());

    expect(sender.sent).toHaveLength(1);
    expect(sender.sent[0]!.to).toBe("15555550100");
    expect(sender.sent[0]!.text).toBe("hello from ai");
    expect(store.sent).toHaveLength(1);
    expect(store.sent[0]!.messageId).toBe("33333333-3333-3333-3333-333333333333");
    expect(store.sent[0]!.wamid).toBe("wamid.sent.1");
    expect(store.failed).toHaveLength(0);
  });

  it("marks the row failed when the content_type is unsupported", async () => {
    const sender = new InMemoryWhatsAppSender();
    const store = new FakeStore();
    const consumer = new OutboundConsumer({ sender, store, logger: console });

    await consumer.handle(buildJob({ content_type: "image", text: null }));

    expect(sender.sent).toHaveLength(0);
    expect(store.failed).toHaveLength(1);
    expect(store.failed[0]!.reason).toMatch(/unsupported outbound content_type/);
  });

  it("marks the row failed on permanent sender errors without re-throwing", async () => {
    const permanentSender: WhatsAppSender = {
      async sendText() {
        throw new WhatsAppSendError("bad token", 401, false, "unauthorized");
      },
    };
    const store = new FakeStore();
    const consumer = new OutboundConsumer({ sender: permanentSender, store, logger: console });

    await expect(consumer.handle(buildJob())).resolves.toBeUndefined();
    expect(store.failed).toHaveLength(1);
    expect(store.failed[0]!.reason).toContain("bad token");
  });

  it("re-throws transient errors so AMQP redelivers via DLX", async () => {
    const transientSender: WhatsAppSender = {
      async sendText() {
        throw new WhatsAppSendError("meta 503", 503, true, "upstream down");
      },
    };
    const store = new FakeStore();
    const consumer = new OutboundConsumer({ sender: transientSender, store, logger: console });

    await expect(consumer.handle(buildJob())).rejects.toBeInstanceOf(WhatsAppSendError);
    expect(store.failed).toHaveLength(1); // still recorded the attempt
  });

  it("rejects invalid JSON with a clear error", async () => {
    const sender = new InMemoryWhatsAppSender();
    const store = new FakeStore();
    const consumer = new OutboundConsumer({ sender, store, logger: console });

    await expect(consumer.handle(Buffer.from("not-json"))).rejects.toThrow(/valid JSON/);
    expect(sender.sent).toHaveLength(0);
    expect(store.failed).toHaveLength(0);
  });
});
