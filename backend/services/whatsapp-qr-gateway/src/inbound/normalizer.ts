// Baileys WAMessage → canonical InboundMessageEnvelope normalizer.
//
// Called for every message in a `messages.upsert` notify event. Returns null
// for messages we intentionally skip (own sends, group JIDs, parse errors).

import type { WAMessage } from "@whiskeysockets/baileys";

import {
  type InboundMessageEnvelope,
  SCHEMA_VERSION,
} from "@utl/shared-node";

export interface AccountContext {
  companyId: string;
  whatsappAccountId: string;
  eventId: string;
}

type MessageType = InboundMessageEnvelope["message"]["type"];

const MEDIA_TYPES: MessageType[] = ["image", "audio", "video", "document", "sticker"];

function detectType(msg: WAMessage): MessageType {
  const m = msg.message;
  if (!m) return "unknown";
  if (m.conversation !== undefined || m.extendedTextMessage !== undefined) return "text";
  if (m.imageMessage !== undefined) return "image";
  if (m.documentMessage !== undefined) return "document";
  if (m.audioMessage !== undefined) return "audio";
  if (m.videoMessage !== undefined) return "video";
  if (m.stickerMessage !== undefined) return "sticker";
  if (m.reactionMessage !== undefined) return "reaction";
  return "unknown";
}

function extractText(msg: WAMessage, type: MessageType): string | undefined {
  const m = msg.message;
  if (!m) return undefined;

  if (type === "text") {
    if (typeof m.conversation === "string") return m.conversation;
    if (m.extendedTextMessage?.text) return m.extendedTextMessage.text;
    return undefined;
  }

  // For media types, surface the caption if present.
  if (MEDIA_TYPES.includes(type)) {
    const block = m[`${type}Message` as keyof typeof m] as Record<string, unknown> | undefined;
    if (block && typeof block["caption"] === "string" && block["caption"].length > 0) {
      return block["caption"] as string;
    }
  }

  return undefined;
}

function toIso(ts: WAMessage["messageTimestamp"]): string {
  if (ts === undefined || ts === null) return new Date().toISOString();
  // Baileys may return a Long (proto Long) or a number.
  const asNumber = typeof ts === "object" && ts !== null && "toNumber" in ts
    ? (ts as { toNumber(): number }).toNumber()
    : Number(ts);
  return new Date(asNumber * 1000).toISOString();
}

export function normalizeBaileysMessage(
  msg: WAMessage,
  accountContext: AccountContext,
): InboundMessageEnvelope | null {
  try {
    // Skip our own outbound echoes.
    if (msg.key.fromMe === true) return null;

    const remoteJid = msg.key.remoteJid ?? "";

    // Skip group and broadcast JIDs (contain '@g.us', '@broadcast', etc.).
    if (!remoteJid.endsWith("@s.whatsapp.net")) {
      console.warn("inbound.skip.non_dm: skipping non-DM JID", { remoteJid, wamid: msg.key.id });
      return null;
    }

    const wamid = msg.key.id;
    if (!wamid) return null;

    const wa_id = remoteJid.replace(/@s\.whatsapp\.net$/, "");
    const type = detectType(msg);
    const text = extractText(msg, type);
    const timestamp = toIso(msg.messageTimestamp);

    if (MEDIA_TYPES.includes(type)) {
      console.warn("inbound.media.no_s3_upload: media received — object_key not populated (S3 upload is a follow-up)", { type, wamid });
    }

    const envelope: InboundMessageEnvelope = {
      schema_version: SCHEMA_VERSION,
      event_id: accountContext.eventId,
      company_id: accountContext.companyId,
      whatsapp_account_id: accountContext.whatsappAccountId,
      conversation_key: {
        wa_id,
        ...(msg.pushName ? { contact_name: msg.pushName } : {}),
      },
      message: {
        wamid,
        type,
        ...(text !== undefined ? { text } : {}),
        timestamp,
      },
      raw: msg,
    };

    return envelope;
  } catch (err) {
    console.warn("inbound.normalize.error: failed to normalize Baileys message", { err, wamid: msg?.key?.id });
    return null;
  }
}
