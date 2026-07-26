// Canonical event shapes shared between the gateway and downstream Python consumers.
//
// The Python side mirrors these in `utl_shared/schemas/`. If either side changes
// the payload shape, bump `SCHEMA_VERSION` and record the change in
// `utl_shared/schemas/CHANGELOG.md`.

import { z } from "zod";

export const SCHEMA_VERSION = "1.0.0";

export const inboundMediaSchema = z.object({
  id: z.string().optional(),
  mime_type: z.string().optional(),
  sha256: z.string().optional(),
  object_key: z.string().optional(),
});

export const inboundMessageContentSchema = z.object({
  wamid: z.string(),
  type: z.enum([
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
    "unknown",
  ]),
  text: z.string().optional(),
  media: inboundMediaSchema.optional(),
  context: z
    .object({
      quoted_wamid: z.string().optional(),
    })
    .optional(),
  timestamp: z.string(),
});

export const inboundConversationKeySchema = z.object({
  wa_id: z.string(),
  contact_name: z.string().optional(),
});

export const inboundMessageEnvelopeSchema = z.object({
  schema_version: z.string(),
  event_id: z.string(),
  company_id: z.string(),
  whatsapp_account_id: z.string(),
  conversation_key: inboundConversationKeySchema,
  message: inboundMessageContentSchema,
  raw: z.unknown(),
});

export type InboundMessageEnvelope = z.infer<typeof inboundMessageEnvelopeSchema>;

export const statusUpdateSchema = z.object({
  schema_version: z.string(),
  event_id: z.string(),
  company_id: z.string(),
  whatsapp_account_id: z.string(),
  wamid: z.string(),
  status: z.enum(["sent", "delivered", "read", "failed"]),
  timestamp: z.string(),
  error: z
    .object({
      code: z.number().optional(),
      title: z.string().optional(),
      message: z.string().optional(),
    })
    .optional(),
  raw: z.unknown(),
});

export type StatusUpdate = z.infer<typeof statusUpdateSchema>;
