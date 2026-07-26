// GET /webhook — Meta subscription verification.
// POST /webhook — raw-body-preserving receiver with HMAC verify + normalize + publish.

import { randomUUID } from "node:crypto";

import type { FastifyInstance, FastifyReply, FastifyRequest } from "fastify";

import { verifyMetaSignature } from "@utl/shared-node";

import type { PgAccountResolver } from "../accountResolver.js";
import type { WebhookIdempotencyLedger } from "../idempotency.js";
import { normalizeMetaWebhook } from "../normalizer.js";
import type { EventPublisher } from "../publisher.js";

interface WebhookVerifyQuery {
  "hub.mode"?: string;
  "hub.verify_token"?: string;
  "hub.challenge"?: string;
}

export interface WebhookRouteDeps {
  appSecret: string;
  publisher: EventPublisher;
  idempotency: WebhookIdempotencyLedger;
  resolver: PgAccountResolver;
  fallbackVerifyToken?: string;
}

export async function registerWebhookRoutes(
  app: FastifyInstance,
  deps: WebhookRouteDeps,
): Promise<void> {
  // GET /webhook — Meta calls this once at subscription time. We echo `hub.challenge`
  // iff the verify_token matches. Meta does not include `phone_number_id`, so we accept
  // any of our registered verify tokens (any tenant match wins).
  app.get<{ Querystring: WebhookVerifyQuery }>(
    "/webhook",
    async (req, reply) => {
      const mode = req.query["hub.mode"];
      const token = req.query["hub.verify_token"];
      const challenge = req.query["hub.challenge"];

      if (mode !== "subscribe" || !token || !challenge) {
        return reply.code(400).send({
          error: {
            code: "webhook.verify.bad_query",
            message: "Missing hub.mode/token/challenge",
          },
        });
      }

      const matches = await verifyTokenMatchesAnyAccount(deps, token);
      if (!matches) {
        req.log.warn({ event: "webhook.verify.token_mismatch" }, "verify token mismatch");
        return reply.code(403).send({
          error: { code: "webhook.verify.forbidden", message: "verify token mismatch" },
        });
      }
      return reply.code(200).type("text/plain").send(challenge);
    },
  );

  // POST /webhook — raw body captured via addContentTypeParser below.
  app.post("/webhook", async (req, reply) => {
    return handlePostWebhook(req, reply, deps);
  });
}

async function verifyTokenMatchesAnyAccount(
  deps: WebhookRouteDeps,
  token: string,
): Promise<boolean> {
  if (deps.fallbackVerifyToken && token === deps.fallbackVerifyToken) return true;
  // The resolver caches per phone_number_id; for GET we don't know the phone. Query the
  // DB directly for a matching verify_token — cheap, once per subscription lifetime.
  const rows = await (deps.resolver as unknown as {
    pool: import("pg").Pool;
  }).pool.query<{ exists: boolean }>(
    `SELECT true AS exists FROM whatsapp_accounts WHERE webhook_verify_token = $1 AND deleted_at IS NULL LIMIT 1`,
    [token],
  );
  return rows.rowCount ? true : false;
}

async function handlePostWebhook(
  req: FastifyRequest,
  reply: FastifyReply,
  deps: WebhookRouteDeps,
): Promise<FastifyReply> {
  const rawBody = (req as FastifyRequest & { rawBody?: Buffer }).rawBody;
  const signatureHeader = req.headers["x-hub-signature-256"];
  const signature = Array.isArray(signatureHeader) ? signatureHeader[0] : signatureHeader;

  if (!rawBody) {
    return reply.code(400).send({
      error: { code: "webhook.body.missing", message: "raw body not captured" },
    });
  }

  const signatureOk = verifyMetaSignature({
    rawBody,
    header: signature,
    appSecret: deps.appSecret,
  });
  if (!signatureOk) {
    req.log.warn({ event: "webhook.signature.invalid" }, "signature verification failed");
    return reply.code(401).send({
      error: { code: "webhook.signature.invalid", message: "signature mismatch" },
    });
  }

  let payload: unknown;
  try {
    payload = JSON.parse(rawBody.toString("utf8"));
  } catch (err) {
    return reply.code(400).send({
      error: { code: "webhook.body.invalid_json", message: (err as Error).message },
    });
  }

  const externalId = extractExternalId(payload);
  const eventId = externalId ?? randomUUID();
  const correlationId = String(req.headers["x-correlation-id"] ?? eventId);

  // Idempotency ledger: duplicate deliveries short-circuit with 200.
  const record = await deps.idempotency.record({
    source: "meta",
    externalId: eventId,
    payload,
  });
  if (!record.fresh) {
    req.log.info(
      { event: "webhook.duplicate", eventId, correlationId },
      "duplicate webhook delivery — ack without republish",
    );
    return reply.code(200).send({ status: "duplicate" });
  }

  try {
    const normalized = await normalizeMetaWebhook(payload, eventId, deps.resolver);
    for (const message of normalized.messages) {
      await deps.publisher.publishMessage(message, correlationId);
    }
    for (const status of normalized.statuses) {
      await deps.publisher.publishStatus(status, correlationId);
    }
    if (normalized.unresolvedPhoneNumberIds.length > 0) {
      req.log.warn(
        {
          event: "webhook.phone_unresolved",
          unresolved: normalized.unresolvedPhoneNumberIds,
        },
        "webhook referenced phone_number_ids we don't have on file",
      );
    }
    await deps.idempotency.markProcessed("meta", eventId);
    return reply.code(200).send({
      status: "ok",
      messages: normalized.messages.length,
      statuses: normalized.statuses.length,
    });
  } catch (err) {
    const message = (err as Error).message ?? String(err);
    req.log.error({ event: "webhook.process_failed", err: message }, "webhook processing failed");
    await deps.idempotency.markFailed("meta", eventId, message);
    return reply
      .code(500)
      .send({ error: { code: "webhook.process_failed", message } });
  }
}

function extractExternalId(payload: unknown): string | undefined {
  if (!payload || typeof payload !== "object") return undefined;
  // Meta puts an `entry[0].id` and a per-change nonce; the object-level `entry[0].id` is
  // the most stable dedupe key. If we can't find it, fall back to a UUID.
  const entry = (payload as { entry?: unknown }).entry;
  if (!Array.isArray(entry) || entry.length === 0) return undefined;
  const first = entry[0] as { id?: unknown };
  return typeof first.id === "string" ? first.id : undefined;
}
