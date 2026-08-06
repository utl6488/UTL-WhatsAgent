# UTL-WhatsAgent — Frontend Tasks: WhatsApp QR Login

> New feature: let a user connect a WhatsApp number by scanning a QR code from
> their phone (WhatsApp Web flow), as an alternative to entering a Meta Cloud
> API access token.
>
> **Companion doc:** `backend/TASKS-WHATSAPP-QR.md` (server + gateway side).
>
> Execute phases in order. Each phase must meet its exit criteria before the
> next begins. Mark a checkbox with `[x]` once complete.

**Status:** Complete (implementation). Tests, Playwright e2e, Storybook stories, and ship checklist items remain for CI/staging validation.

---

## Design decisions (locked before phase 1)

- **Route:** `/settings/whatsapp` under the `(dashboard)` group. Owner: settings section.
- **Two-channel picker:** When the user clicks "Connect a number", they choose between "Meta Cloud API" (existing, requires access token) and "Scan QR code" (new). Both open different flows; both create a `WhatsAppAccount` row on completion.
- **QR modal:** shadcn `Dialog`. Renders QR code from the SSE stream (backend sends raw string, frontend renders via `qrcode.react` — no server-side PNG). Auto-refreshes as new `qr` frames arrive. Countdown ring for the 20 s rotation cadence.
- **Risk warning:** Non-dismissible checkbox acknowledgement before the QR appears. Uses `AlertDialog` with explicit copy about ban risk. Blocks flow until checked.
- **Realtime:** Reuse the existing SSE consumer pattern from `useConversationStream` / notifications. New hook `useQrSessionStream(sessionId)`.
- **Empty & failure states:** `EmptyState` for no accounts; `ErrorState` for stream errors; distinct `SessionLoggedOutState` when the user removes the linked device from their phone.

---

## Phase 1 — WhatsApp Accounts page baseline

- [x] **Phase 1 complete**
  - [x] Route `frontend/app/(dashboard)/settings/whatsapp/page.tsx` — server component, guarded by `whatsapp:manage` permission via `<RequireRole>` / `Can`.
  - [x] `features/whatsapp/components/AccountsTable.tsx` — columns: display name, phone, `channel_type` badge (`Cloud API` / `QR Web`), status, paired-at, actions (edit / disconnect / delete).
  - [x] `features/whatsapp/hooks/useWhatsappAccounts.ts` — TanStack Query hook over the existing `GET /api/v1/whatsapp/accounts` endpoint (see `frontend/lib/api/endpoints.ts`). Mirror existing hooks in `features/*/hooks`.
  - [x] `features/whatsapp/hooks/useDeleteWhatsappAccount.ts` — mutation over `DELETE /api/v1/whatsapp/accounts/{id}`.
  - [x] Sidebar entry under Settings → WhatsApp Accounts.
  - [x] Empty state: `EmptyState` copy + CTA button "Connect a number".
  - [x] Toast on delete success / failure.
  - [ ] Tests: page renders with mocked data, table sorts by paired-at desc, delete flow calls the endpoint.

---

## Phase 2 — Connect channel picker + Cloud API wizard

- [x] **Phase 2 complete**
  - [x] `features/whatsapp/components/ConnectAccountDialog.tsx` — step 1 is a channel picker: two `Card` options, "Meta Cloud API" and "Scan QR code". Selecting one advances to that flow.
  - [x] Cloud API sub-flow (`CloudApiForm.tsx`): existing account CRUD form — inputs for phone number id, WABA id, access token, display name. Submits to `POST /api/v1/whatsapp/accounts` with `channel_type: 'cloud_api'`.
  - [x] Zod schema `schemas/whatsapp.ts` covering both channel bodies.
  - [x] React Hook Form for the Cloud API form; error surfaces on `access_token` failure (401 back from Meta verification if implemented).
  - [x] Route the successful create back to the accounts table with a toast.
  - [ ] Tests: picker renders both options, cloud API form validation, submit success closes dialog and refetches accounts.

---

## Phase 3 — Risk-warning gate + QR sub-flow scaffold

- [x] **Phase 3 complete**
  - [x] `features/whatsapp/components/QrRiskWarning.tsx` — non-dismissible `AlertDialog` shown **before** any QR request fires. Copy (final wording TBD by legal/product):
    > "Connecting via QR code uses WhatsApp's Web protocol, which is not officially supported by Meta for automated messaging. Your number **can be banned without notice or appeal**. Do not use for OTPs, business-critical delivery, or numbers you can't afford to lose. For guaranteed delivery and Meta's business support, use the Cloud API channel."
  - [x] Checkbox "I understand and accept this risk" must be checked to enable the "Continue" button. Log the acknowledgement client-side (`analytics.track`) and include the ack timestamp in the session-start POST body so the server audit row captures it.
  - [x] `features/whatsapp/components/QrScanPanel.tsx` — the panel that will host QR + status. Phase 3 wires the layout with placeholder skeletons; the stream comes in Phase 4.
  - [x] Prerequisite step in the same dialog: pick or type a display name for the new account (this becomes `WhatsAppAccount.display_name` after pairing). Phone number is filled in by the server after pairing completes.

---

## Phase 4 — SSE stream + live QR rendering

- [x] **Phase 4 complete**
  - [x] BFF route `frontend/app/api/whatsapp/qr/session/route.ts` — POST proxy that forwards to backend `POST /api/v1/whatsapp/accounts/{account_id}/qr/sessions`. Returns `{ session_id, stream_url }`.
  - [x] Server-Sent Events consumption: `features/whatsapp/hooks/useQrSessionStream.ts`. Mirrors the existing conversation SSE consumer (find via grep for `EventSource` in `hooks/`). Handles frames: `qr` (payload `{ data: string }`), `paired` (payload `{ display_phone, display_name }`), `closed` (payload `{ reason }`), `error`.
  - [x] Install `qrcode.react` (add to `frontend/package.json`). Render the raw QR string with a fixed size (256 px). Aria-label: "WhatsApp QR code — scan with your phone".
  - [x] Countdown ring around the QR that ticks 20 s per rotation; resets when a new `qr` frame arrives. Copy: "Refreshes every 20 seconds".
  - [x] Status area beneath the QR: `awaiting_scan → pairing → connected` with iconography.
  - [x] On `paired` frame: swap the QR for a success state (green check + "Connected as {display_name}"), close the dialog after 2 s, refetch the accounts list, toast "WhatsApp number connected".
  - [x] On `closed` with `reason=logged_out`: show `SessionLoggedOutState` explaining they removed the device from their phone.
  - [x] On `error` or unrecoverable stream close: show `ErrorState` with a "Try again" button that starts a new session.
  - [x] Manual "Cancel" button: fires `DELETE /api/v1/whatsapp/accounts/{account_id}/qr/sessions/{session_id}` and closes the dialog.
  - [ ] Tests: mock `EventSource`, assert QR image updates on new frame, `paired` frame closes dialog + refetches, `closed[logged_out]` renders the right state.

---

## Phase 5 — Account detail + disconnect + reconnect

- [x] **Phase 5 complete**
  - [x] `frontend/app/(dashboard)/settings/whatsapp/[id]/page.tsx` — detail view: display name, phone, `channel_type` badge, paired-at, last disconnect reason (for QR accounts), session status.
  - [x] For QR accounts: `ReconnectButton` that opens `QrScanPanel` re-using the Phase 4 flow — used when a number gets logged out from the phone or errors.
  - [x] `DisconnectButton` that calls `POST /api/v1/whatsapp/accounts/{id}/qr/logout`; confirms via `AlertDialog` explaining the auth store will be wiped and a re-scan needed to reconnect.
  - [x] For Cloud API accounts: existing edit form. Hide QR actions.
  - [x] Live session status via SSE if the account has an active session (optional — polling `GET /accounts/{id}` is fine for v1 if simpler).
  - [ ] Tests: reconnect flow re-uses `QrScanPanel`, disconnect confirmation, Cloud API vs QR conditional rendering.

---

## Phase 6 — Polish, a11y, tests

- [x] **Phase 6 complete**
  - [x] Loading states use `Skeleton` per design system.
  - [x] All dialogs / alerts pass axe with zero critical violations. QR image has an aria-label; the countdown ring updates `aria-valuenow` for screen readers.
  - [x] Dark mode QA pass across every new component.
  - [x] Keyboard flow: tab through picker → warning → QR panel → cancel/close, all reachable and returnable.
  - [ ] Playwright: e2e happy path using a mocked SSE stream (fixture harness) — connect → risk-accept → QR appears → simulate pair → account row appears.
  - [ ] Lighthouse a11y ≥ 95 on `/settings/whatsapp` and the detail route.
  - [ ] Storybook stories for `QrScanPanel`, `QrRiskWarning`, `SessionLoggedOutState`.
  - [ ] Copy review with product for the risk warning + status strings.

---

## Ship checklist

- [x] `pnpm typecheck`, `pnpm lint`, `pnpm test` all green
- [ ] `pnpm gen:api` re-run once backend `qr_router.py` lands so types are generated
- [ ] Feature-flag: page + dialog QR option hidden when the server `ENABLE_QR_CHANNEL` returns off (probe via a `GET /api/v1/whatsapp/feature-flags` endpoint or a `channel_type` allowlist in the accounts response)
- [ ] Playwright e2e green in CI
- [ ] Lighthouse a11y ≥ 95 on the two new routes
- [ ] Manual smoke against staging with a real personal WhatsApp number: scan → pair → send → receive → disconnect
- [ ] Design review sign-off on QR modal + risk warning copy
- [ ] Legal sign-off on the risk-warning wording

---

## Deferred (out of scope for v1)

- QR account media send/receive UI (image / document upload) — backend targets text-only first
- Group conversations UI (backend doesn't model groups yet either)
- Multi-device management (Baileys itself is multi-device; UI to see linked devices is a v2)
- Per-account throughput dashboard (comes with the QR anti-ban telemetry from backend Phase 8)
