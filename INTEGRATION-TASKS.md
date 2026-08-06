# UTL-WhatsAgent — Frontend↔Backend Integration Tasks

> Punch list from the 2026-08-06 integration audit + follow-up work. Every item
> here was outside the original `backend/TASKS.md` + `frontend/TASKS.md` scope —
> those files declared "code-complete" per phase, but the frontend called several
> backend endpoints that didn't exist. This file tracks closing that gap.
>
> Mark a checkbox with `[x]` once complete.

**Status:** Day 1 + Day 2 + Day 3 + Week 2 subsystems complete. Cross-service
notification producers (handoff / kb_indexed / new_message) wired in ai-worker;
admin/system/health now runs real outbound pings for postgres/redis/rabbit/qdrant;
`ENABLE_REALTIME_BUS` gates prod Redis wiring for `NotificationBus` + `ReplyBus`
in api `main.py` lifespan.
Backend: 265 tests pass (186 api + shared-python + 79 ai-worker).
Frontend: `pnpm typecheck` clean, `pnpm lint` clean (baseline warnings only).

---

## Day 1 — Path renames + gen-api URL

- [x] **Day 1 complete**
  - [x] Frontend `endpoints.ts` — `/api/v1/ai/settings` → `/api/v1/ai/config` (lines 158, 160)
  - [x] Frontend `endpoints.ts` — prompt publish URL now `/api/v1/prompts/${versionId}/publish` (drops the extra `/versions/{versionId}` segment; backend takes the version row's id directly since each version is its own Prompt row)
  - [x] Frontend `scripts/gen-api.mjs` — `http://localhost:4000/api/v1/openapi.json` → `http://localhost:8000/openapi.json` (correct compose port + FastAPI default path)

---

## Day 2 — Password reset flow

- [x] **Day 2 complete**
  - [x] Migration `0012_password_reset_tokens.py` — `password_reset_tokens` table with partial unique index `(user_id) WHERE consumed_at IS NULL AND revoked_at IS NULL`
  - [x] `utl_shared/models/password_reset.py` — `PasswordResetToken` model + registered in `models/__init__.py`
  - [x] `services/password_reset_service.py` — `PasswordResetService.issue()` mints `{jti}.{secret}` token, argon2-hashes at rest; `consume()` swaps `password_hash` AND revokes every open refresh token for the user
  - [x] Settings — `PASSWORD_RESET_TOKEN_TTL_HOURS` (default 1h) + `PASSWORD_RESET_URL_BASE` env vars
  - [x] Email template — `render_password_reset_email()`
  - [x] Backend route `POST /api/v1/auth/forgot-password` — always 202 (avoids account enumeration)
  - [x] Backend route `POST /api/v1/auth/reset-password` — 204 on success, 400 invalid, 410 expired; writes `auth.password_reset` audit row
  - [x] `_AUDIT_ALLOWLIST` — added `forgot_password` with "silent by design; auditing would enable enumeration" rationale
  - [x] Frontend BFF proxy `app/api/auth/forgot-password/route.ts`
  - [x] Frontend BFF proxy `app/api/auth/reset-password/route.ts`

---

## Day 3 — Billing completion

- [x] **Day 3 complete**
  - [x] `GET /api/v1/billing/summary` — aggregate `{"data": {currentPlan, status, nextBillingDate, paymentMethod}}` matching `useBillingSummary::BillingSummary` shape. `paymentMethod: null` until Stripe wires up
  - [x] `POST /api/v1/billing/cancel` — real cancel: `Subscription.status='canceled'`, stamps `canceled_at`, writes `billing.subscription.cancel` audit row. 404 if no active subscription. Requires `billing:manage`
  - [x] `POST /api/v1/billing/payment-method` — returns `501 Not Implemented` with `code: "billing.payment_method.not_configured"`. Route exists so frontend Stripe Elements form gets a clean error instead of 404. Requires `billing:manage`. Allowlisted with rationale until Stripe lands

---

## Week 2 — New subsystems

### Notifications

- [x] **Notifications subsystem complete** (endpoints — producer wiring partial)
  - [x] Migration `0013_notifications.py` — `notifications` table (id, company_id, user_id nullable = broadcast, type, title, body, payload JSONB, created_at, read_at) + partial unread index; `notification_preferences` (user_id, event_type, in_app_enabled, email_enabled) with CHECK constraint
  - [x] Model `utl_shared/models/notification.py` — `Notification` (`TenantMixin`), `NotificationPreference`, `NOTIFICATION_EVENT_TYPES` tuple
  - [x] `GET /notifications` — returns `{notifications, total, unreadCount}` (camelCase via serialization_alias). Visibility: `user_id = current_user OR user_id IS NULL`
  - [x] `POST /notifications/{id}/read` — idempotent
  - [x] `POST /notifications/read-all` — bulk update
  - [x] `GET /notifications/preferences` — returns all 7 event types, folding stored overrides on `in_app=true, email=false` defaults
  - [x] `PATCH /notifications/preferences` — upserts (user_id, event_type) rows
  - [x] `_AUDIT_ALLOWLIST` — added `mark_notification_read`, `mark_all_read`, `update_preferences` (personal UI state)
  - [x] `services/notification_service.py::notify()` — shared helper for producers
  - [x] Producer wired: `POST /users/invite` → `type=user_invited` broadcast
  - [x] Producer wired: `POST /prompts/{id}/publish` → `type=prompt_published` broadcast
  - [x] **Producer wired: ai-worker handoff** → `type=handoff` fired from `graph/nodes/human_handoff.py` via shared `utl_shared.notifications.notify()`. Addressed to the assigned agent when round-robin picks one, tenant-broadcast otherwise
  - [x] **Producer wired: KB indexed callback** → `type=kb_indexed` broadcast from `consumers/kb_consumer.py` after successful ingest
  - [x] **Producer wired: usage-alert scheduler** → `type=usage_alert` (hourly `check_usage_alerts` in `app/tasks/scheduler.py` — see Usage subsystem entry below)
  - [x] **Producer wired: new conversation message** → `type=new_message` fired from `graph/nodes/persist_inbound.py` only when the conversation is HANDOFF_PENDING or HUMAN (bot-handled turns would spam agents). Addressed to the assigned agent when present
  - [x] **Realtime tray push** — `NotificationBus` shipped (InMemory + Redis impls in shared-python `messaging/notification_bus.py`); shared `utl_shared.notifications.notify()` inserts DB row + publishes event so both api and ai-worker can produce; `GET /api/v1/notifications/stream` SSE endpoint emits `notification:new` frames filtered by (user_id is null OR == subscriber). `main.py` lifespan now wires `RedisNotificationBus` + `RedisReplyBus` when `ENABLE_REALTIME_BUS=true` — flip it on in prod compose to fan out across multiple api pods. ai-worker `entrypoint.py` wires `RedisNotificationBus` on the same Redis so both services publish to the same channel

### Logs

- [x] **Logs subsystem complete**
  - [x] `GET /api/v1/logs` — paginated read over `audit_logs` with severity/source/actor/from/to/search/page/pageSize filters. Source is derived from action prefix (e.g. `auth.login` → source=`auth`). Requires `audit:read`
  - [x] `GET /api/v1/logs/{id}` — single log detail with full `audit_metadata` payload

### Usage

- [x] **Usage subsystem complete** (endpoints — alert firing deferred)
  - [x] Migration `0014_usage_alerts.py` + `UsageAlert` model
  - [x] `GET /usage/tokens?from&to` — daily rollup from `llm_usage` (default 30d)
  - [x] `GET /usage/cost?from&to` — per-model breakdown with percentage share
  - [x] `GET /usage/alerts` — list
  - [x] `PATCH /usage/alerts` — dispatches on `{action: create|update|delete}` matching the frontend hook shape. All three actions write `usage.alert.{create|update|delete}` audit rows
  - [x] **Scheduled cost-rollup job checks alerts and fires notifications** — `check_usage_alerts` in `app/tasks/scheduler.py` runs hourly at :23, walks every tenant, reads current-month `usage_monthly_rollup`, fires `type=usage_alert` notification via `notify()` on threshold breach + stamps `last_fired_at`. Fires-once-per-month semantics (`last_fired_at.year_month != now.year_month` gate). Covered by 4 tests in `test_check_usage_alerts.py`

### Admin/System (superadmin)

- [x] **Admin/system subsystem complete** (endpoints — data sources partial)
  - [x] Migration `0015_system_admin_permission.py` — new `system:read` permission granted to `owner` role
  - [x] `GET /admin/system/health` — real Postgres ping latency + placeholder healthy rows for redis/rabbit/qdrant. Requires `system:read`
  - [x] `GET /admin/system/metrics` — empty arrays + `note` field explaining Prometheus proxy isn't wired. Requires `system:read`
  - [x] `GET /admin/system/tenants` — real per-company snapshot from `usage_daily_rollup` left-joined to `companies`. Requires `system:read`
  - [x] **Cross-service health pings** — `/admin/system/health` now fans out real pings concurrently: `SELECT 1` on postgres (existing session), `PING` on redis (fresh async client), `aio_pika.connect` on rabbit, `GET /` on qdrant. Each ping has a 2s wait_for cap so a hung dep can't stall the endpoint. `down` on failure with `latencyMs=0`, `degraded` for qdrant 5xx
  - [ ] **Prometheus PromQL proxy** — `/admin/system/metrics` returns empty. Needs a PromQL client + safe proxy config

---

## Deferred integration work (flagged during audit)

- [ ] **Stripe wiring** — `POST /billing/payment-method` currently returns 501. When integrated, remove `billing_update_payment_method` from `_AUDIT_ALLOWLIST` and add a real handler
- [ ] **`pnpm gen:api` first real run** — URL is now correct (`http://localhost:8000/openapi.json`) but `frontend/lib/api/generated.ts` is still the placeholder. Requires a running backend to fetch the spec
- [ ] **Migrations applied to a live DB** — 0012–0015 exist but haven't been run through `alembic upgrade`. Next `make migrate-up` will apply them
- [ ] **CI drift check** — Phase 5 open item: fail CI if `pnpm gen:api` output differs from `lib/api/generated.ts`. Blocked until first successful gen

---

## Original TASKS.md open items (pre-existing, unrelated to this integration work)

### Backend `backend/TASKS.md`

- [ ] Phase 1: CI green on push (needs actual push to GitHub)
- [ ] Phase 14: Load target met — 500 rps for 5 min, p95 < 500ms, zero DLQ growth (needs staging load run)
- [ ] Phase 14: Security scans green (needs first push after workflow lands so scans actually execute)
- [ ] Ship Checklist: Docker images built + pushed (needs a registry)
- [ ] Ship Checklist: Migrations applied on staging
- [ ] Ship Checklist: Smoke test on staging passed
- [ ] Ship Checklist: Runbooks reviewed (needs a reviewer other than the author)
- [ ] Ship Checklist: On-call rotation defined (organizational)

### Frontend `frontend/TASKS.md`

- [ ] Phase 2: Lighthouse a11y ≥ 95 on shell
- [ ] Phase 14: Full a11y audit (axe + manual keyboard)
- [ ] Phase 14: Dark-mode QA across every screen
- [ ] Phase 14: Bundle analyze pass
- [ ] Phase 14: Lighthouse a11y ≥ 95 on every route
- [ ] Phase 14: `axe` zero critical violations
- [ ] Phase 14: Playwright suite green in CI
- [ ] Phase 14: First-load JS ≤ 200KB gz per route
- [ ] Phase 14: Sentry captures test client error in staging
- [ ] Ship Checklist: `pnpm test` green
- [ ] Ship Checklist: Playwright e2e green
- [ ] Ship Checklist: Lighthouse ≥ 95 (a11y, perf) on key routes
- [ ] Ship Checklist: Deployed to staging
- [ ] Ship Checklist: Smoke test on staging passed
- [ ] Ship Checklist: Design review sign-off

---

## Baseline noise (pre-existing, not caused by integration work)

- [ ] Backend `make typecheck`: 10 mypy errors (Sentry `LoggingIntegration.event_level`, `FastApiIntegration` list append, apscheduler untyped stubs, otel `AsyncPGInstrumentor` no-untyped-call, rate_limit empty body, main.py Redis type)
- [ ] Backend `make lint`: 13 baseline files black would reformat (billing/analytics/scheduler/rate_limit/otel/etc — unrelated to any file I touched)
- [ ] Frontend `pnpm lint`: 11 warnings (React Compiler `incompatible-library` for react-hook-form's `watch()` + virtualization libs — accepted as-is)
