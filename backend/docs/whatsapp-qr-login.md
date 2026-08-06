# WhatsApp QR Login — Design Doc

> The what and why for the QR-code login channel. Operational reference:
> `whatsapp-qr-runbook.md`. Task list: `../TASKS-WHATSAPP-QR.md`.

## Problem

The product supports connecting a tenant's WhatsApp number via the Meta Cloud
API — the user obtains an access token from Meta and pastes it into the UI. This
requires a Business Portfolio, a WABA, and (usually) a paid Meta plan. Many
prospective users don't have that setup; they have a plain WhatsApp Business
number on their phone.

We add a second channel type: pair the phone by scanning a QR code (the same
flow WhatsApp Web uses). No Meta account. No API key. The number is linked to
the platform as a "device" from WhatsApp's perspective.

## Non-goals

- Replacing the Cloud API path — that's still the recommended channel for any
  business that can obtain access.
- Guaranteeing delivery — Meta bans unofficial-client numbers routinely; the
  product surfaces this risk explicitly and gates start-session on an
  acknowledgement checkbox.
- Media parity — text-only in v1. Image/document/audio/video ship as follow-ups.
- Group messages — v1 skips group JIDs at the normalizer.

## Architecture

```
       ┌───────────────────────────────────────┐
       │             Postgres                  │
       │  whatsapp_accounts  ← channel_type    │
       │  wa_qr_credentials  ← auth blob       │
       │  wa_qr_keys         ← Baileys keys    │
       │  wa_qr_sessions     ← pairing state   │
       └───────────────────────────────────────┘
                     ▲                    ▲
      writes         │                    │  reads/writes
                     │                    │
   ┌──────────────────────┐        ┌───────────────────────┐
   │  FastAPI (api)       │        │  whatsapp-qr-gateway  │
   │  ─ POST /qr/sessions │        │  ─ Baileys sockets    │
   │  ─ GET  /qr/.../stream (SSE)  │  ─ AMQP outbound      │
   │  ─ POST /qr/logout   │        │  ─ AMQP inbound pub   │
   └──────────────────────┘        └───────────────────────┘
              │                              │
              └─────── Redis pub/sub ────────┘
                  qr:control  (api → gateway)
                  qr:session:{id}  (gateway → api SSE)
                  qr:owner:{account_id}  (pod ownership)
                  qr:gateway:{hostname}  (pod heartbeat)
                              │
                              ▼
                     ┌──────────────────┐
                     │    RabbitMQ      │
                     │  whatsapp.inbound (topic) — gateway → ai-worker    │
                     │  whatsapp.outbound (topic) — ai-worker → gateway   │
                     │    ├─ send.{company_id}     → Cloud API queue      │
                     │    └─ send.qr.{company_id}  → QR queue             │
                     └──────────────────┘
```

Key design invariants:

- **The API is stateless** with respect to Baileys — the gateway owns every WS.
  The API never imports Baileys.
- **One pod owns each session** at any time. Ownership lives in Redis
  (`qr:owner:{account_id}`), TTL-refreshed every 10 s. Other pods refuse
  concurrent starts and requeue outbound messages so the owner picks them up.
- **The `channel_type` discriminator** on `whatsapp_accounts` routes both
  outbound (via routing key) and API validation (QR endpoints reject Cloud API
  accounts and vice versa).
- **The ai-worker is channel-agnostic**. Inbound messages published by either
  gateway share the same `InboundMessageEnvelope` schema and land in the same
  `whatsapp.inbound.ai` queue.

## Encryption

The Baileys auth store is full-account-takeover material. Both the credentials
blob (`AuthenticationCreds`) and every key entry (`pre-key`, `session`,
`sender-key`, `app-state-sync-key`) are encrypted at rest with the same
`TokenCipher` KEK that protects Cloud API access tokens.

The cipher format is Fernet — chosen to reuse the existing Python
implementation. The Node side (`whatsapp-qr-gateway/src/tokenCipher.ts`)
implements the same 0x80 || timestamp(8B) || IV(16B) || AES-128-CBC(body) ||
HMAC-SHA256(32B) blob, base64url-encoded. See the existing Cloud API gateway's
`tokenCipher.ts` for the counterpart used to decrypt Meta access tokens.

## Feature flag

`ENABLE_QR_CHANNEL` on the api (default `false`). When off:

- `POST /whatsapp/accounts` rejects `channel_type: 'qr_web'` with 400.
- All `/whatsapp/accounts/{id}/qr/*` endpoints 404 (invisible surface).
- Existing paired accounts continue to work in the gateway if pods are running,
  but users can't reach them through the API.

The frontend probes the flag via the accounts-list response and hides the QR
option in the connect dialog when disabled.

## ToS / ban risk

Meta's ToS (as of 2026) explicitly forbid third-party AI chatbot distribution
via the multi-device protocol. Field reports put unofficial-client account
lifetime at 2–8 weeks under commercial send patterns.

**Product surfaces the risk with a mandatory checkbox acknowledgement.** The
timestamp of the ack is persisted on `wa_qr_sessions.risk_acknowledged_at` so
post-hoc audit can prove informed consent.

Mitigations built into the gateway:
- Warmup ramp (20 → 60 → 200 → 500 msg/day by number age).
- Per-second cap of 1 msg/number.
- Presence simulation (`composing` → jittered delay → `paused` → send).
- Read-receipt emit within 10–30 s of inbound.
- (Product-layer) refuse cold outbound to unknown contacts.

None of these guarantee no ban — they lower the probability. The runbook
covers the "number banned" workflow.

## Open items

Tracked in `../TASKS-WHATSAPP-QR.md`:

- Media parity (image / document / audio / video)
- Group support
- Sentry wiring in the gateway
- Prometheus `/metrics` scrape
- Live-migration session hand-off on scale events
- Fallback to whatsmeow / neonize if Baileys stability degrades
