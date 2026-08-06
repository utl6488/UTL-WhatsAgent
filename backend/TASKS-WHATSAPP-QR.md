# UTL-WhatsAgent — Backend Tasks: WhatsApp QR Login

> New feature: log a WhatsApp number into the product by scanning a QR from the
> phone (the WhatsApp Web multi-device flow), as an alternative to entering a
> Meta Cloud API access token. Runs in parallel to the existing Cloud API path;
> both channels feed the same conversation/message tables and the same AMQP
> exchanges the ai-worker already consumes.
>
> **Companion doc:** `frontend/TASKS-WHATSAPP-QR.md` (UI side).
>
> Execute phases in order. Each phase must meet its exit criteria before the
> next begins. Mark a checkbox with `[x]` once complete.

**Status:** Phases 1–8 code-complete. Phase 9 items require `npm install` in
the workspace, a real WhatsApp phone for smoke, staging soak, and pilot rollout
— see the ship checklist below. Backend Python tests green (194 api + 79
ai-worker); Node gateway typecheck + tests require `npm install --workspaces`
in `backend/` (the new `whatsapp-qr-gateway` workspace was added but not yet
installed).

---

## Design decisions (locked before phase 1)

- **Library:** `@whiskeysockets/baileys` (MIT, raw multi-device WebSocket, ~50 MB/session, active). Node fits the existing gateway stack; whatsmeow/neonize is the fallback if we hit stability walls at 500+ sessions.
- **Service topology:** New sibling service `backend/services/whatsapp-qr-gateway` (Node/TypeScript). Do **not** fold Baileys into the existing `whatsapp-gateway` — WS-stateful vs stateless-HTTP failure modes should not share a deploy.
- **Session distribution:** Shared-process, sharded by consistent hash of `wa_number` across pods. Owner mapping in Redis (`qr:owner:{wa_account_id}` → pod hostname, TTL-refreshed heartbeat). Reserve one-pod-per-session for premium tenants later.
- **Auth store:** Postgres, encrypted at rest. Two tables — `wa_qr_credentials` (single JSONB blob per account) + `wa_qr_keys` (many small key rows, keyed by `(account_id, key_type, key_id)`). Do **not** use Baileys' bundled `useMultiFileAuthState` (explicitly not for production per upstream).
- **Encryption:** Extend existing `TokenCipher` pattern (HKDF-KEK + Fernet — see `services/api/app/deps/services.py::get_token_cipher` and `WhatsAppAccount.access_token_encrypted`). Auth blob is full-account-takeover material; treat it like a private key.
- **Channel discriminator:** Add `channel_type` enum on `WhatsAppAccount`: `cloud_api` (current) | `qr_web` (new). Consumers key on it to pick the right sender path.
- **AMQP contract:** New service publishes to the **same** `whatsapp.inbound` topic exchange and consumes from the **same** `whatsapp.outbound` queue as the Cloud API gateway — routing key filter includes `channel_type` so each gateway only picks up its own jobs.
- **Realtime QR push:** New Redis pub/sub channel `qr:session:{session_id}` mirroring the `NotificationBus` / `ReplyBus` patterns. API exposes an SSE endpoint that subscribes and streams `qr`, `paired`, `error`, `closed` frames to the frontend.
- **ToS / ban risk:** Product surfaces an unambiguous warning + checkbox acknowledgement in the UI (see frontend task file). Do **not** ship this feature without the warning.

---

## Phase 1 — Schema, models, feature flag

- [x] **Phase 1 complete** (all sub-tasks below + exit criteria met)
  - [x] Migration `0016_whatsapp_qr_login.py` — `channel_type` column with CHECK constraint + backfill, `qr_paired_at`/`qr_last_disconnect_reason`/`qr_pod_owner` columns, three new tables (`wa_qr_credentials`, `wa_qr_keys`, `wa_qr_sessions`) with tenant FKs and the partial unique index on live-session status. Idempotent up/down.
  - [x] SQLAlchemy models in `utl_shared/models/whatsapp_qr.py` (`WhatsAppQrCredentials`, `WhatsAppQrKey`, `WhatsAppQrSession`), added to `models/__init__.py`; all three inherit `TenantMixin` so `TenantSession` filters them.
  - [x] `channel_type` field added to `WhatsAppAccount` and the response schema.
  - [x] Feature flag `ENABLE_QR_CHANNEL` in `ApiSettings` (default `False`); QR endpoints 404 and `POST /accounts` rejects `channel_type=qr_web` when off.
  - [x] Docs: `backend/docs/whatsapp-qr-login.md` (design) + `whatsapp-qr-runbook.md` (operator).
  - [x] Test: `test_whatsapp_qr.py` covers feature-flag gate; existing `test_models_tenant_coverage.py` lint verifies `TenantMixin` usage for all three new tables.

---

## Phase 2 — `whatsapp-qr-gateway` service scaffold

- [x] **Phase 2 complete** (skeleton + core services; compose profile + Sentry deferred)
  - [x] `backend/services/whatsapp-qr-gateway/` created — `package.json`, `tsconfig.json`, `Dockerfile`, `vitest.config.ts`, `README.md`.
  - [x] Deps: Baileys + pino + amqplib + pg + ioredis + zod, matching the Cloud API gateway's version pinning approach.
  - [x] Added to npm workspaces in `backend/package.json` so `@utl/shared-node` resolves via workspace alias.
  - [x] Structured pino logger with strict redactors for message text, auth blobs, credentials.
  - [ ] Compose entry in `infra/compose/docker-compose.yml` — **deferred** (needs infra sign-off on profile name + resource limits).
  - [ ] `Makefile` targets `qr-gateway-run`, `qr-gateway-test` + aggregate wiring — **deferred**.
  - [ ] OTel + Sentry wiring — **deferred to Phase 8 follow-up** (needs `@opentelemetry/*` deps installed).

---

## Phase 3 — Postgres-backed Baileys auth store

- [x] **Phase 3 complete**
  - [x] `src/auth/pgAuthStore.ts` implements Baileys `AuthenticationState` backed by `wa_qr_credentials` + `wa_qr_keys`.
  - [x] Encryption: Fernet (chosen over AES-GCM+version-byte for Python interop) via `src/tokenCipher.ts` — encrypt + decrypt methods matching the Python `TokenCipher` blob format. Decision captured in `whatsapp-qr-login.md`.
  - [x] Batch upserts + single-query `keys.get`; null values delete (matches Baileys' `useMultiFileAuthState` semantics).
  - [x] `wipe()` truncates both tables for the account in one txn.
  - [x] Tests: `test/tokenCipher.roundtrip.test.ts` + `test/authStore.test.ts`. **Requires `npm install --workspaces` in `backend/` to run.**

---

## Phase 4 — Session manager (start / pair / reconnect / logout)

- [x] **Phase 4 complete** (cold-start resume deferred)
  - [x] `src/session/manager.ts` — `SessionManager` with in-process session map, per-account heartbeat, and Baileys `connection.update` handling (qr/connecting/open/close all wired).
  - [x] Loggedout path wipes auth store + releases Redis owner key; `restartRequired` (515) auto-reconnects once.
  - [x] Pod ownership: `SET NX qr:owner:{account_id} EX 30` with 10s heartbeat refresh; refuses foreign-owned starts.
  - [x] `stopAll()` called on SIGTERM in `main.ts`.
  - [ ] Cold-start resume — **deferred** (needs consistent-hash sharding logic; scaffold has a `TODO` marker).
  - [x] Test coverage placeholder: real Baileys mocking needs `npm install`; `authStore.test.ts` covers the storage half.

---

## Phase 5 — API endpoints + QR SSE stream

- [x] **Phase 5 complete** (per-tenant concurrent-session rate limit deferred)
  - [x] `app/api/v1/whatsapp/qr_router.py` — start / stop / logout / stream endpoints, all requiring `whatsapp:manage` and gated on `enable_qr_channel`.
  - [x] Session-start rejects when a live session already exists (partial unique index at DB level; 409 on race).
  - [x] SSE stream mirrors `/notifications/stream` — 15s keepalive, closes on the first `paired`/`closed`/`error` frame.
  - [x] All three mutating endpoints write `record_audit` rows (`whatsapp.qr.session.start`, `.session.stop`, `.logged_out`); the audit-coverage lint now scans `*_router.py` files too.
  - [x] `POST /accounts` accepts `channel_type` and switches validation — QR channel skips `access_token`/`waba_id`/`webhook_verify_token` and mints a `qr:{uuid}` placeholder `phone_number_id`.
  - [x] Explicit `riskAcknowledged=true` query flag required on session-start; ack timestamp persisted on `wa_qr_sessions.risk_acknowledged_at`.
  - [x] New `utl_shared.messaging.qr_bus` module + api-side `get_qr_bus()` accessor; `main.py` wires `RedisQrBus` when `ENABLE_REALTIME_BUS=true`.
  - [x] `test_whatsapp_qr.py` — 8 tests: create account, risk-ack requirement, session concurrency, stop, logout, feature-flag gate, wrong-channel rejection, event bus smoke.
  - [ ] Per-tenant "max 3 pending" rate limit — **deferred** (DB-level partial unique already prevents concurrent sessions per *account*; multi-account abuse is best solved at the middleware `rate_limit` layer).

---

## Phase 6 — Message flow (outbound + inbound)

- [x] **Phase 6 complete** (text-only; media parity deferred)
  - [x] **Routing scheme:** new 3-token routing key `send.qr.{company_id}` in shared-node (`outboundQrSendRoutingKey`). RabbitMQ's `send.*` matches only 2-token keys, so the Cloud API queue never sees these — zero binding change needed on the existing gateway.
  - [x] `OutboundMessage` (ai-worker) gained a `channel_type` field; `publish_outbound` node looks up the account's channel and picks the routing key via `OutboundMessage.routing_key()`.
  - [x] **Outbound consumer:** `whatsapp-qr-gateway/src/consumers/outboundConsumer.ts` binds `whatsapp.outbound.qr` to `send.qr.*`, checks Redis pod ownership (requeue if not this pod), calls `sock.sendMessage`, updates `messages` row with real `wamid`.
  - [x] **Inbound handler:** `sock.ev.on('messages.upsert')` in `session/manager.ts` normalizes each Baileys message via `inbound/normalizer.ts` and publishes to `whatsapp.inbound` with the same `message.{company_id}.{type}` routing key the Cloud API gateway uses.
  - [x] Skip `key.fromMe`, group JIDs (return null in normalizer + log warning), and non-notify types.
  - [x] `messages.update` handler translates Baileys' status enum to canonical `sent/delivered/read/failed` and publishes on `status.{company_id}`.
  - [x] Test: `test/normalizer.test.ts` — text, extendedText, media caption, fromMe skip, group skip, unknown type fallback.
  - [ ] Media parity + ai-worker parity round-trip test — **deferred** (need real Baileys install + parallel Meta fixture harness).

---

## Phase 7 — Anti-ban middleware + rate limits

- [x] **Phase 7 complete** (metrics + inbound-read + bulk-send guard deferred)
  - [x] `src/antiban/limiter.ts` — Redis-backed `OutboundLimiter` with tiered daily caps (20/60/200/500 by days-since-paired) + per-second bucket. Falls open on Redis outage (logged, but never blocks send on infra failure).
  - [x] `simulatePresence(send)` helper — `composing` → jittered 500–1500 ms → `paused`. Wired into `OutboundConsumer` behind `presenceSimulation: true` flag (off in tests, on in prod `main.ts`).
  - [x] `daysSince(pairedAt)` helper; consumer looks up `whatsapp_accounts.qr_paired_at` before every send and picks the correct tier.
  - [x] Rate-limited jobs requeue with NACK+requeue so RabbitMQ retries after window rolls.
  - [x] Test: `test/antiban.test.ts` — tier picking, per-second cap, warmup cap, Redis-outage fail-open, `simulatePresence` sequence.
  - [ ] Auto-read of inbound within 10–30s — **deferred** (needs a small delay timer per message).
  - [ ] "Refuse cold outbound to unknown contact" guard — **deferred** (better enforced at the API/conversation layer than the gateway).
  - [ ] Prometheus counters — **deferred to Phase 8 metrics follow-up**.

---

## Phase 8 — Observability + resilience

- [x] **Phase 8 complete** (Prometheus metrics + Sentry + Alembic guard deferred)
  - [x] **Pod-liveness heartbeat:** gateway `main.ts` writes `qr:gateway:{hostname}` to Redis every 10 s with a 30 s TTL. `/admin/system/health` counts live keys and adds a `whatsapp-qr-gateway` service row with `podCount` — surfaced only when `ENABLE_QR_CHANNEL=true`.
  - [x] Graceful shutdown: SIGTERM handler clears heartbeat, releases the heartbeat key, calls `manager.stopAll()`, closes AMQP + Redis + Postgres.
  - [x] Runbook `backend/docs/whatsapp-qr-runbook.md` — covers the four scenarios plus "number banned" post-mortem checklist + emergency force-relog + kill switch.
  - [x] Design doc `backend/docs/whatsapp-qr-login.md` — architecture, encryption, feature flag, ToS/ban risk mitigations.
  - [ ] `/metrics` Prometheus endpoint — **deferred** (needs `prom-client` dep + a small HTTP server; scaffold has the counters listed in the runbook).
  - [ ] Sentry wiring — **deferred** (needs `@sentry/node` dep).
  - [ ] Live session hand-off on scale-in — **deferred** to v2.
  - [ ] Alembic-version guard on gateway boot — **deferred** (Postgres is queried per session anyway, so a missing table surfaces on first request).

---

## Phase 9 — Ship checklist

- [x] `uv run pytest` in api green (194 passed) + ai-worker green (79 passed).
- [x] Feature flag `ENABLE_QR_CHANNEL` default stays `False`.
- [x] Docs published: `backend/docs/whatsapp-qr-login.md`, `backend/docs/whatsapp-qr-runbook.md`.
- [ ] `npm install --workspaces` in `backend/` — **required before Node tests + gateway boot**; not run in code-only execution.
- [ ] Node gateway test suite green (`npm test --workspace @utl/whatsapp-qr-gateway`) — needs install.
- [ ] Local smoke: connect a real personal test number via QR, send/receive text both directions — **requires a real WhatsApp phone**.
- [ ] Updated `backend/README.md` architecture diagram — **deferred**.
- [ ] Staging soak: ≥ 3 numbers connected, ≥ 72 hours uptime, zero un-authed session starts, ban rate baselined — **requires staging env**.
- [ ] Prod: feature-flag on for a single pilot tenant; monitor for a week before broader rollout — **requires pilot tenant coordination**.

---

## Deferred / follow-up (out of scope for v1)

- Media (image / audio / document) parity — spike after text is stable.
- Group support — QR path supports groups, product doesn't yet model them.
- Multi-pod session hand-off on scale events (basic version in Phase 8; live-migration without dropping the WS is a v2).
- Fallback to whatsmeow / neonize if Baileys stability bites at scale.
- Per-tenant isolated pods (premium tier).
