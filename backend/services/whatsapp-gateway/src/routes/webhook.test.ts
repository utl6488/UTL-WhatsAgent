import { createHmac } from "node:crypto";

import { beforeEach, describe, expect, it } from "vitest";

import type { PgAccountResolver } from "../accountResolver.js";
import { createApp } from "../app.js";
import type { GatewayEnv } from "../config.js";
import type { WebhookIdempotencyLedger } from "../idempotency.js";
import { InMemoryEventPublisher } from "../publisher.js";

const APP_SECRET = "unit-test-app-secret";
const VERIFY_TOKEN = "unit-test-verify";

class FakeIdempotencyLedger implements Pick<WebhookIdempotencyLedger, "record" | "markProcessed" | "markFailed"> {
  readonly seen = new Set<string>();
  readonly processed = new Set<string>();
  readonly failed = new Map<string, string>();

  async record({
    externalId,
  }: {
    source: string;
    externalId: string;
    payload: unknown;
  }): Promise<{ fresh: boolean }> {
    if (this.seen.has(externalId)) return { fresh: false };
    this.seen.add(externalId);
    return { fresh: true };
  }

  async markProcessed(_source: string, externalId: string): Promise<void> {
    this.processed.add(externalId);
  }

  async markFailed(_source: string, externalId: string, error: string): Promise<void> {
    this.failed.set(externalId, error);
  }
}

class FakeResolver {
  constructor(
    private readonly rows: Record<
      string,
      { companyId: string; whatsappAccountId: string; verifyToken: string }
    >,
  ) {}

  async resolve(
    phoneNumberId: string,
  ): Promise<{ companyId: string; whatsappAccountId: string } | null> {
    const row = this.rows[phoneNumberId];
    return row ? { companyId: row.companyId, whatsappAccountId: row.whatsappAccountId } : null;
  }

  // routes/webhook.ts casts the resolver to `{ pool }` for the GET verify-token query.
  // The fake exposes a matching shape so the cast still succeeds; the query "returns"
  // a row when a stored verify token matches.
  readonly pool = {
    query: async (_sql: string, params: readonly unknown[]) => {
      const [token] = params;
      const hit = Object.values(this.rows).some((r) => r.verifyToken === token);
      return { rowCount: hit ? 1 : 0, rows: hit ? [{ exists: true }] : [] };
    },
  };
}

function baseEnv(): GatewayEnv {
  return {
    APP_ENV: "test",
    SERVICE_NAME: "utl-whatsapp-gateway-test",
    LOG_LEVEL: "warn",
    LOG_PRETTY: undefined as unknown as GatewayEnv["LOG_PRETTY"],
    OTEL_EXPORTER_OTLP_ENDPOINT: undefined,
    OTEL_SERVICE_NAME: undefined,
    GATEWAY_HOST: "0.0.0.0",
    GATEWAY_PORT: 0,
    META_APP_SECRET: APP_SECRET,
    META_GRAPH_BASE_URL: "https://graph.facebook.com",
    META_GRAPH_VERSION: "v20.0",
    WEBHOOK_MAX_BODY_BYTES: 1_048_576,
    RABBITMQ_URL: "amqp://",
    DATABASE_URL: "postgres://",
    TOKEN_ENCRYPTION_KEY: "unit-test-token-kek",
    OUTBOUND_CONSUMER_ENABLED: "0",
  };
}

function signBody(body: string): string {
  return "sha256=" + createHmac("sha256", APP_SECRET).update(body).digest("hex");
}

function buildEnvelopePayload(overrides: { entryId?: string } = {}): {
  raw: string;
  json: unknown;
} {
  const payload = {
    object: "whatsapp_business_account",
    entry: [
      {
        id: overrides.entryId ?? "entry-id-1",
        changes: [
          {
            value: {
              metadata: { phone_number_id: "PHONE_A", display_phone_number: "+15551230000" },
              contacts: [{ wa_id: "15555550100", profile: { name: "Alice" } }],
              messages: [
                {
                  from: "15555550100",
                  id: "wamid.abc",
                  timestamp: "1721770000",
                  type: "text",
                  text: { body: "hi" },
                },
              ],
            },
          },
        ],
      },
    ],
  };
  return { raw: JSON.stringify(payload), json: payload };
}

interface Ctx {
  publisher: InMemoryEventPublisher;
  idempotency: FakeIdempotencyLedger;
  resolver: FakeResolver;
}

async function buildApp(ctx: Ctx) {
  const app = createApp({
    env: baseEnv(),
    publisher: ctx.publisher,
    idempotency: ctx.idempotency as unknown as WebhookIdempotencyLedger,
    resolver: ctx.resolver as unknown as PgAccountResolver,
  });
  await app.ready();
  return app;
}

describe("GET /webhook", () => {
  let ctx: Ctx;
  beforeEach(() => {
    ctx = {
      publisher: new InMemoryEventPublisher(),
      idempotency: new FakeIdempotencyLedger(),
      resolver: new FakeResolver({
        PHONE_A: {
          companyId: "company-a",
          whatsappAccountId: "acct-a",
          verifyToken: VERIFY_TOKEN,
        },
      }),
    };
  });

  it("returns the challenge when verify_token matches an account", async () => {
    const app = await buildApp(ctx);
    const resp = await app.inject({
      method: "GET",
      url: `/webhook?hub.mode=subscribe&hub.verify_token=${VERIFY_TOKEN}&hub.challenge=12345`,
    });
    expect(resp.statusCode).toBe(200);
    expect(resp.body).toBe("12345");
    await app.close();
  });

  it("returns 403 when verify_token is wrong", async () => {
    const app = await buildApp(ctx);
    const resp = await app.inject({
      method: "GET",
      url: "/webhook?hub.mode=subscribe&hub.verify_token=nope&hub.challenge=12345",
    });
    expect(resp.statusCode).toBe(403);
    await app.close();
  });

  it("returns 400 when the query is malformed", async () => {
    const app = await buildApp(ctx);
    const resp = await app.inject({ method: "GET", url: "/webhook?hub.mode=hello" });
    expect(resp.statusCode).toBe(400);
    await app.close();
  });
});

describe("POST /webhook", () => {
  let ctx: Ctx;
  beforeEach(() => {
    ctx = {
      publisher: new InMemoryEventPublisher(),
      idempotency: new FakeIdempotencyLedger(),
      resolver: new FakeResolver({
        PHONE_A: {
          companyId: "company-a",
          whatsappAccountId: "acct-a",
          verifyToken: VERIFY_TOKEN,
        },
      }),
    };
  });

  it("publishes a normalized message for a signed webhook", async () => {
    const app = await buildApp(ctx);
    const { raw } = buildEnvelopePayload();
    const resp = await app.inject({
      method: "POST",
      url: "/webhook",
      headers: {
        "content-type": "application/json",
        "x-hub-signature-256": signBody(raw),
      },
      payload: raw,
    });
    expect(resp.statusCode).toBe(200);
    expect(ctx.publisher.messages).toHaveLength(1);
    const published = ctx.publisher.messages[0]!;
    expect(published.routingKey).toBe("message.company-a.text");
    expect(published.envelope.message.text).toBe("hi");
    expect(ctx.idempotency.processed.has("entry-id-1")).toBe(true);
    await app.close();
  });

  it("returns 401 on signature mismatch and does NOT publish", async () => {
    const app = await buildApp(ctx);
    const { raw } = buildEnvelopePayload();
    const resp = await app.inject({
      method: "POST",
      url: "/webhook",
      headers: {
        "content-type": "application/json",
        "x-hub-signature-256": "sha256=deadbeef",
      },
      payload: raw,
    });
    expect(resp.statusCode).toBe(401);
    expect(ctx.publisher.messages).toHaveLength(0);
    await app.close();
  });

  it("returns 200 without republishing for a duplicate event", async () => {
    const app = await buildApp(ctx);
    const { raw } = buildEnvelopePayload({ entryId: "dup-id" });
    const signed = signBody(raw);

    const first = await app.inject({
      method: "POST",
      url: "/webhook",
      headers: { "content-type": "application/json", "x-hub-signature-256": signed },
      payload: raw,
    });
    expect(first.statusCode).toBe(200);
    expect(ctx.publisher.messages).toHaveLength(1);

    const second = await app.inject({
      method: "POST",
      url: "/webhook",
      headers: { "content-type": "application/json", "x-hub-signature-256": signed },
      payload: raw,
    });
    expect(second.statusCode).toBe(200);
    expect(JSON.parse(second.body)).toMatchObject({ status: "duplicate" });
    expect(ctx.publisher.messages).toHaveLength(1); // no new publish
    await app.close();
  });
});
