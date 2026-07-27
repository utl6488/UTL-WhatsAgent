// WhatsApp Cloud API sender.
//
// Phase 8 supports the text-message shape; media/interactive/etc. arrive in Phase 12
// alongside the multi-channel scope. On success the returned wamid is the one Meta
// assigns — we hand it back so the outbound consumer can update the row.

import type { Pool } from "pg";

import { TokenCipher, TokenCipherError } from "./tokenCipher.js";

export interface SendTextArgs {
  whatsappAccountId: string;
  to: string;
  text: string;
}

export interface SendResult {
  wamid: string;
}

export class WhatsAppSendError extends Error {
  constructor(
    message: string,
    readonly statusCode: number | undefined,
    readonly transient: boolean,
    readonly body?: string,
  ) {
    super(message);
    this.name = "WhatsAppSendError";
  }
}

export interface WhatsAppSender {
  sendText(args: SendTextArgs): Promise<SendResult>;
}

interface AccountCredentials {
  phoneNumberId: string;
  accessToken: string;
}

async function loadAccountCredentials(
  pool: Pool,
  cipher: TokenCipher,
  whatsappAccountId: string,
): Promise<AccountCredentials> {
  const rows = await pool.query<{
    phone_number_id: string;
    access_token_encrypted: string;
  }>(
    `SELECT phone_number_id, access_token_encrypted
       FROM whatsapp_accounts
      WHERE id = $1 AND deleted_at IS NULL
      LIMIT 1`,
    [whatsappAccountId],
  );
  const row = rows.rows[0];
  if (!row) {
    throw new WhatsAppSendError(
      `whatsapp_accounts row not found: ${whatsappAccountId}`,
      undefined,
      false,
    );
  }
  try {
    return {
      phoneNumberId: row.phone_number_id,
      accessToken: cipher.decrypt(row.access_token_encrypted),
    };
  } catch (err) {
    if (err instanceof TokenCipherError) {
      throw new WhatsAppSendError(
        `access token could not be decrypted: ${err.message}`,
        undefined,
        false,
      );
    }
    throw err;
  }
}

/** Real sender: POSTs to Meta's Graph API. */
export class HttpWhatsAppSender implements WhatsAppSender {
  constructor(
    private readonly pool: Pool,
    private readonly cipher: TokenCipher,
    private readonly opts: {
      baseUrl: string;
      apiVersion: string;
      /** Injected in tests. Defaults to `globalThis.fetch`. */
      fetchImpl?: typeof fetch;
    },
  ) {}

  async sendText(args: SendTextArgs): Promise<SendResult> {
    const creds = await loadAccountCredentials(this.pool, this.cipher, args.whatsappAccountId);
    const url = `${this.opts.baseUrl.replace(/\/$/, "")}/${this.opts.apiVersion}/${creds.phoneNumberId}/messages`;
    const fetchImpl = this.opts.fetchImpl ?? globalThis.fetch;

    const response = await fetchImpl(url, {
      method: "POST",
      headers: {
        "content-type": "application/json",
        authorization: `Bearer ${creds.accessToken}`,
      },
      body: JSON.stringify({
        messaging_product: "whatsapp",
        recipient_type: "individual",
        to: args.to,
        type: "text",
        text: { body: args.text.slice(0, 4096) },
      }),
    });

    const bodyText = await response.text();
    if (!response.ok) {
      throw new WhatsAppSendError(
        `meta send failed: ${response.status}`,
        response.status,
        response.status >= 500 || response.status === 429,
        bodyText,
      );
    }

    let parsed: unknown;
    try {
      parsed = JSON.parse(bodyText);
    } catch {
      throw new WhatsAppSendError(
        "meta send returned non-JSON body",
        response.status,
        false,
        bodyText,
      );
    }

    const wamid = extractWamid(parsed);
    if (!wamid) {
      throw new WhatsAppSendError("meta response missing wamid", response.status, false, bodyText);
    }
    return { wamid };
  }
}

function extractWamid(payload: unknown): string | undefined {
  if (
    payload &&
    typeof payload === "object" &&
    "messages" in payload &&
    Array.isArray((payload as { messages: unknown[] }).messages)
  ) {
    const first = (payload as { messages: Array<{ id?: string }> }).messages[0];
    return first?.id;
  }
  return undefined;
}

/** In-memory sender for tests. Records every send call and returns a synthetic wamid. */
export class InMemoryWhatsAppSender implements WhatsAppSender {
  readonly sent: Array<SendTextArgs & { wamid: string }> = [];
  private counter = 0;

  async sendText(args: SendTextArgs): Promise<SendResult> {
    const wamid = `wamid.sent.${++this.counter}`;
    this.sent.push({ ...args, wamid });
    return { wamid };
  }
}
