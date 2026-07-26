// Meta webhook → canonical event normalizer.
//
// Meta's payload is a nested envelope of `entry[].changes[].value` blocks. Each block
// can carry inbound messages, status callbacks, and contact metadata simultaneously.
// This module flattens that into a flat list of canonical envelopes (see @utl/shared-node
// schemas) so the publisher can route each one on its own routing key.

import {
  type InboundMessageEnvelope,
  SCHEMA_VERSION,
  type StatusUpdate,
} from "@utl/shared-node";

/**
 * Meta payload types are opaque to this module — we walk them with `unknown` +
 * defensive checks. Anything we don't recognize routes to `unknown` message type
 * and gets published anyway, so consumers can see it in the DLQ if desired.
 */
type MetaEntry = {
  changes?: Array<{
    value?: {
      metadata?: {
        phone_number_id?: string;
        display_phone_number?: string;
      };
      messages?: Array<Record<string, unknown>>;
      statuses?: Array<Record<string, unknown>>;
      contacts?: Array<{ wa_id?: string; profile?: { name?: string } }>;
    };
  }>;
};

export interface NormalizedEvents {
  messages: InboundMessageEnvelope[];
  statuses: StatusUpdate[];
  unresolvedPhoneNumberIds: string[];
}

export interface AccountResolver {
  /**
   * Given a Meta `phone_number_id`, return the tenant's account row.
   * Return `null` if the phone is unknown to us (we saw a webhook for an unregistered
   * number — the gateway logs + ACKs; the ledger still records receipt).
   */
  resolve(phoneNumberId: string): Promise<{ companyId: string; whatsappAccountId: string } | null>;
}

export async function normalizeMetaWebhook(
  payload: unknown,
  eventId: string,
  resolver: AccountResolver,
): Promise<NormalizedEvents> {
  const out: NormalizedEvents = {
    messages: [],
    statuses: [],
    unresolvedPhoneNumberIds: [],
  };

  const entries = extractEntries(payload);
  for (const entry of entries) {
    for (const change of entry.changes ?? []) {
      const value = change.value;
      if (!value?.metadata?.phone_number_id) continue;
      const phoneNumberId = value.metadata.phone_number_id;

      const account = await resolver.resolve(phoneNumberId);
      if (!account) {
        out.unresolvedPhoneNumberIds.push(phoneNumberId);
        continue;
      }

      const contactByWaId = new Map<string, string | undefined>();
      for (const contact of value.contacts ?? []) {
        if (contact.wa_id) contactByWaId.set(contact.wa_id, contact.profile?.name);
      }

      for (const msg of value.messages ?? []) {
        const envelope = normalizeMessage({
          raw: msg,
          eventId,
          companyId: account.companyId,
          whatsappAccountId: account.whatsappAccountId,
          contactByWaId,
        });
        if (envelope) out.messages.push(envelope);
      }

      for (const status of value.statuses ?? []) {
        const update = normalizeStatus({
          raw: status,
          eventId,
          companyId: account.companyId,
          whatsappAccountId: account.whatsappAccountId,
        });
        if (update) out.statuses.push(update);
      }
    }
  }

  return out;
}

function extractEntries(payload: unknown): MetaEntry[] {
  if (!payload || typeof payload !== "object") return [];
  const record = payload as Record<string, unknown>;
  const entries = record.entry;
  if (!Array.isArray(entries)) return [];
  return entries as MetaEntry[];
}

interface MessageBuildInput {
  raw: Record<string, unknown>;
  eventId: string;
  companyId: string;
  whatsappAccountId: string;
  contactByWaId: Map<string, string | undefined>;
}

function normalizeMessage(input: MessageBuildInput): InboundMessageEnvelope | null {
  const raw = input.raw;
  const wamid = typeof raw.id === "string" ? raw.id : undefined;
  const from = typeof raw.from === "string" ? raw.from : undefined;
  const timestamp = typeof raw.timestamp === "string" ? raw.timestamp : undefined;
  if (!wamid || !from || !timestamp) return null;

  const type = normalizeType(typeof raw.type === "string" ? raw.type : "unknown");

  let text: string | undefined;
  if (
    type === "text" &&
    raw.text &&
    typeof raw.text === "object" &&
    typeof (raw.text as { body?: unknown }).body === "string"
  ) {
    text = (raw.text as { body: string }).body;
  }

  const media = extractMedia(raw, type);
  const contextWamid = extractContextWamid(raw);
  const contactName = input.contactByWaId.get(from);

  return {
    schema_version: SCHEMA_VERSION,
    event_id: input.eventId,
    company_id: input.companyId,
    whatsapp_account_id: input.whatsappAccountId,
    conversation_key: {
      wa_id: from,
      ...(contactName ? { contact_name: contactName } : {}),
    },
    message: {
      wamid,
      type,
      ...(text !== undefined ? { text } : {}),
      ...(media ? { media } : {}),
      ...(contextWamid ? { context: { quoted_wamid: contextWamid } } : {}),
      timestamp,
    },
    raw,
  };
}

function normalizeType(raw: string): InboundMessageEnvelope["message"]["type"] {
  const known: InboundMessageEnvelope["message"]["type"][] = [
    "text",
    "image",
    "audio",
    "video",
    "document",
    "interactive",
    "button",
    "location",
    "reaction",
    "sticker",
    "contacts",
  ];
  return (known.includes(raw as (typeof known)[number]) ? raw : "unknown") as InboundMessageEnvelope["message"]["type"];
}

function extractMedia(
  raw: Record<string, unknown>,
  type: InboundMessageEnvelope["message"]["type"],
): InboundMessageEnvelope["message"]["media"] {
  const mediaTypes: InboundMessageEnvelope["message"]["type"][] = [
    "image",
    "audio",
    "video",
    "document",
    "sticker",
  ];
  if (!mediaTypes.includes(type)) return undefined;
  const block = raw[type];
  if (!block || typeof block !== "object") return undefined;
  const b = block as Record<string, unknown>;
  const media: NonNullable<InboundMessageEnvelope["message"]["media"]> = {};
  if (typeof b.id === "string") media.id = b.id;
  if (typeof b.mime_type === "string") media.mime_type = b.mime_type;
  if (typeof b.sha256 === "string") media.sha256 = b.sha256;
  return Object.keys(media).length ? media : undefined;
}

function extractContextWamid(raw: Record<string, unknown>): string | undefined {
  const ctx = raw.context;
  if (!ctx || typeof ctx !== "object") return undefined;
  const id = (ctx as { id?: unknown }).id;
  return typeof id === "string" ? id : undefined;
}

interface StatusBuildInput {
  raw: Record<string, unknown>;
  eventId: string;
  companyId: string;
  whatsappAccountId: string;
}

function normalizeStatus(input: StatusBuildInput): StatusUpdate | null {
  const raw = input.raw;
  const wamid = typeof raw.id === "string" ? raw.id : undefined;
  const status = typeof raw.status === "string" ? raw.status : undefined;
  const timestamp = typeof raw.timestamp === "string" ? raw.timestamp : undefined;
  if (!wamid || !status || !timestamp) return null;
  if (!["sent", "delivered", "read", "failed"].includes(status)) return null;

  const errorsRaw = raw.errors;
  let error: StatusUpdate["error"];
  if (Array.isArray(errorsRaw) && errorsRaw.length > 0) {
    const first = errorsRaw[0] as Record<string, unknown>;
    error = {
      ...(typeof first.code === "number" ? { code: first.code } : {}),
      ...(typeof first.title === "string" ? { title: first.title } : {}),
      ...(typeof first.message === "string" ? { message: first.message } : {}),
    };
  }

  return {
    schema_version: SCHEMA_VERSION,
    event_id: input.eventId,
    company_id: input.companyId,
    whatsapp_account_id: input.whatsappAccountId,
    wamid,
    status: status as StatusUpdate["status"],
    timestamp,
    ...(error ? { error } : {}),
    raw,
  };
}
