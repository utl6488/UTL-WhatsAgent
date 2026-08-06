# whatsapp-qr-gateway

Pairs WhatsApp numbers via QR scan (WhatsApp Web multi-device, powered by [Baileys](https://github.com/WhiskeySockets/Baileys)) and bridges them into the UTL-WhatsAgent platform.

Runs alongside — and completely independent of — the existing `whatsapp-gateway` (Meta Cloud API). Both gateways publish to the same `whatsapp.inbound` AMQP exchange and consume from `whatsapp.outbound`, so the AI worker is channel-agnostic.

> **Do NOT enable in production without setting `ENABLE_QR_CHANNEL=true` on the api service AND displaying the ToS / ban-risk acknowledgement to the operator.** See `backend/docs/whatsapp-qr-login.md`.

---

## How it works

1. The API receives a `POST /accounts/{id}/qr/sessions` request, creates a `wa_qr_sessions` row, and publishes a `start` command to the Redis channel `qr:control`.
2. This gateway is subscribed to `qr:control`. It picks up the command, acquires Redis ownership (`qr:owner:{account_id}`), and opens a Baileys WebSocket session.
3. As Baileys generates QR codes they are published to `qr:session:{session_id}` in Redis. The API's SSE endpoint forwards them to the browser.
4. Once the user scans, Baileys emits `connection === 'open'`. The gateway stamps `whatsapp_accounts.qr_paired_at` and publishes a `paired` event.
5. Inbound messages are forwarded to `whatsapp.inbound` (phase 6). Outbound jobs arrive via `whatsapp.outbound.qr` (phase 6).

Auth blobs (Baileys `AuthenticationCreds` + signal keys) are encrypted with the same Fernet-compatible `TokenCipher` used by the Python API and stored in `wa_qr_credentials` / `wa_qr_keys`.

---

## Running locally

```bash
# From backend/
cp .env.example .env   # set DATABASE_URL, REDIS_URL, RABBITMQ_URL, TOKEN_ENCRYPTION_KEY

# Install (workspace-managed):
npm install

# Dev (hot-reload):
npm -w services/whatsapp-qr-gateway run dev

# Type-check:
npm -w services/whatsapp-qr-gateway run typecheck

# Tests:
npm -w services/whatsapp-qr-gateway test
```

---

## Environment variables

| Variable | Default | Required | Description |
|---|---|---|---|
| `DATABASE_URL` | `postgresql://utl:utl@localhost:5432/utl` | yes | Postgres connection string |
| `REDIS_URL` | `redis://localhost:6379` | yes | Redis connection string |
| `RABBITMQ_URL` | `amqp://guest:guest@localhost:5672/` | phase 6 | RabbitMQ connection string |
| `TOKEN_ENCRYPTION_KEY` | `dev-only-…` | yes | Must match api's `TOKEN_ENCRYPTION_KEY`. KEK for Fernet cipher. **Rotate in prod.** |
| `INBOUND_EXCHANGE` | `whatsapp.inbound` | no | AMQP exchange to publish inbound events to |
| `OUTBOUND_QUEUE` | `whatsapp.outbound.qr` | no | AMQP queue to consume outbound jobs from |
| `POD_HOSTNAME` | `os.hostname()` | no | Injected by Kubernetes as pod name; used for Redis ownership keys |
| `LOG_LEVEL` | `info` | no | `fatal` \| `error` \| `warn` \| `info` \| `debug` \| `trace` |
| `SERVICE_NAME` | `whatsapp-qr-gateway` | no | Appears in structured log records |

---

## Phases not yet implemented

- **Phase 6** — inbound `messages.upsert` handler (publishes to `whatsapp.inbound`) and outbound consumer (reads `whatsapp.outbound.qr`, calls `sock.sendMessage`). TODOs are marked in `src/main.ts` and `src/session/manager.ts`.
- **Phase 7** — anti-ban rate limiting (warmup ramp, per-second token bucket, presence simulation).
- **Phase 8** — `/metrics` endpoint, graceful session hand-off on scale-in, runbook.
