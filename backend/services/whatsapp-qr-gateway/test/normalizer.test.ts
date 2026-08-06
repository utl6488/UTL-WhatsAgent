// Unit tests for the Baileys inbound message normalizer.
//
// We construct minimal WAMessage-shaped objects so tests remain offline and fast.
// The cast `as unknown as WAMsg` satisfies TypeScript without installing Baileys.

import { describe, expect, it } from "vitest";

import { normalizeBaileysMessage } from "../src/inbound/normalizer.js";

// Minimal structural alias — mirrors the fields normalizeBaileysMessage actually reads.
type WAMsg = Parameters<typeof normalizeBaileysMessage>[0];

const BASE_CONTEXT = {
  companyId: "comp-1",
  whatsappAccountId: "acct-1",
  eventId: "evt-1",
};

function makeMsg(overrides: Record<string, unknown>): WAMsg {
  return {
    key: {
      remoteJid: "15551234567@s.whatsapp.net",
      fromMe: false,
      id: "WAMID001",
    },
    messageTimestamp: 1700000000,
    pushName: "Alice",
    message: { conversation: "hello" },
    ...overrides,
  } as unknown as WAMsg;
}

describe("normalizeBaileysMessage", () => {
  it("returns a correct envelope for a conversation text message", () => {
    const msg = makeMsg({});
    const result = normalizeBaileysMessage(msg, BASE_CONTEXT);

    expect(result).not.toBeNull();
    expect(result!.schema_version).toBe("1.0.0");
    expect(result!.company_id).toBe("comp-1");
    expect(result!.whatsapp_account_id).toBe("acct-1");
    expect(result!.event_id).toBe("evt-1");
    expect(result!.conversation_key.wa_id).toBe("15551234567");
    expect(result!.conversation_key.contact_name).toBe("Alice");
    expect(result!.message.wamid).toBe("WAMID001");
    expect(result!.message.type).toBe("text");
    expect(result!.message.text).toBe("hello");
    expect(result!.message.timestamp).toMatch(/^\d{4}-\d{2}-\d{2}T/);
    expect(result!.raw).toBe(msg);
  });

  it("returns a correct envelope for an extendedTextMessage", () => {
    const msg = makeMsg({
      message: { extendedTextMessage: { text: "extended hello" } },
    });
    const result = normalizeBaileysMessage(msg, BASE_CONTEXT);

    expect(result).not.toBeNull();
    expect(result!.message.type).toBe("text");
    expect(result!.message.text).toBe("extended hello");
  });

  it("returns null for fromMe=true (outbound echo)", () => {
    const msg = makeMsg({
      key: { remoteJid: "15551234567@s.whatsapp.net", fromMe: true, id: "WID" },
    });
    const result = normalizeBaileysMessage(msg, BASE_CONTEXT);
    expect(result).toBeNull();
  });

  it("returns null for a group JID", () => {
    const msg = makeMsg({
      key: { remoteJid: "120363000000000001@g.us", fromMe: false, id: "GRPWAMID" },
    });
    const result = normalizeBaileysMessage(msg, BASE_CONTEXT);
    expect(result).toBeNull();
  });

  it("populates text with caption for an image message with a caption", () => {
    const msg = makeMsg({
      message: {
        imageMessage: {
          caption: "Look at this!",
          mimetype: "image/jpeg",
        },
      },
    });
    const result = normalizeBaileysMessage(msg, BASE_CONTEXT);

    expect(result).not.toBeNull();
    expect(result!.message.type).toBe("image");
    expect(result!.message.text).toBe("Look at this!");
  });

  it("falls through to type='unknown' for an unrecognised message shape", () => {
    const msg = makeMsg({
      message: { futureMessageType: { someField: true } },
    });
    const result = normalizeBaileysMessage(msg, BASE_CONTEXT);

    expect(result).not.toBeNull();
    expect(result!.message.type).toBe("unknown");
    expect(result!.message.text).toBeUndefined();
  });

  it("omits contact_name when pushName is absent", () => {
    const msg = makeMsg({ pushName: undefined });
    const result = normalizeBaileysMessage(msg, BASE_CONTEXT);

    expect(result).not.toBeNull();
    expect(result!.conversation_key.contact_name).toBeUndefined();
  });

  it("strips @s.whatsapp.net suffix from wa_id", () => {
    const msg = makeMsg({
      key: { remoteJid: "447911123456@s.whatsapp.net", fromMe: false, id: "UK001" },
    });
    const result = normalizeBaileysMessage(msg, BASE_CONTEXT);

    expect(result).not.toBeNull();
    expect(result!.conversation_key.wa_id).toBe("447911123456");
  });
});
