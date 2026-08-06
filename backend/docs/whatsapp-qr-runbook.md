# WhatsApp QR Login — Operator Runbook

> Companion to `TASKS-WHATSAPP-QR.md`. On-call reference for the sibling
> `whatsapp-qr-gateway` Node service. Not a design doc — problem → diagnosis →
> fix format.

## Preconditions

- `ENABLE_QR_CHANNEL=true` on the api pods (else all QR endpoints 404).
- At least one `whatsapp-qr-gateway` pod is running.
- Redis, Postgres, RabbitMQ are all healthy (`GET /api/v1/admin/system/health`).

The api reports live QR gateway pod count in the health payload as
`services[].podCount` when the service `name == "whatsapp-qr-gateway"`. If
`podCount == 0` the gateway is either down or its heartbeat is stale (30 s TTL,
refreshed every 10 s).

---

## Symptoms and fixes

### "QR code never appears in the modal"

1. Check `GET /api/v1/admin/system/health` — is `whatsapp-qr-gateway.podCount > 0`? If not, the gateway isn't running or Redis is unreachable. Restart the pod or fix Redis.
2. Check the api server logs for `whatsapp.qr.session.start` audit — did the control command actually publish?
3. Check the gateway pod logs for `session.started`. If missing, the pod isn't consuming `qr:control` — check `subRedis.status`.
4. If the gateway logged `session.ownership_refused`, another pod owns this account. Redis key `qr:owner:{accountId}` points at the owner. If that pod is gone but the key wasn't released, delete it: `redis-cli DEL qr:owner:<accountId>` and retry.

### "User scanned, but the modal shows `error`"

1. Check gateway logs for the corresponding `session.close` event. `statusCode` maps to `DisconnectReason` enum values from Baileys.
2. Common values:
   - `401` (`loggedOut`) — expected on device removal; auth store wiped, user must re-scan
   - `515` (`restartRequired`) — Baileys' one-shot reconnect. Should self-heal.
   - `440` (`multideviceMismatch`) — user has too many linked devices; ask them to remove one.
3. Check `wa_qr_sessions` row: `SELECT status, error_reason FROM wa_qr_sessions WHERE id = '<sessionId>'`.

### "Messages aren't being sent"

1. `SELECT status, error FROM messages WHERE id = '<messageId>'`. If `status='failed'`, the `error->>'reason'` explains why.
2. Common reasons:
   - `session_not_found` — the account's WS is closed. Kick a reconnect by fetching `POST /accounts/{id}/qr/sessions?riskAcknowledged=true` (or reboot the pod that owns the account).
   - `content_type_unsupported` — media parity ships in Phase 6 follow-up; text-only for now.
   - `warmup_daily_cap` — the number is still in the anti-ban warmup window. See below.
3. If `status='queued'` but never flips: check `whatsapp.outbound.qr` queue depth in RabbitMQ mgmt UI (`http://<host>:15672`). If piling up, no pod is consuming — check consumer counts.

### "Number banned"

- Not recoverable. The user must obtain a new number and rescan. Meta gives no appeal.
- Post-mortem checklist:
  - Send-rate history: `SELECT date_trunc('hour', sent_at), count(*) FROM messages WHERE whatsapp_account_id=... GROUP BY 1 ORDER BY 1 DESC LIMIT 24`.
  - Did we skip warmup? `SELECT qr_paired_at FROM whatsapp_accounts WHERE id=...` — if <30d and above tier, the limiter should have blocked.
  - Reply ratio: outbound / inbound. Below ~10% correlates with bans.
  - Warn the tenant and update the product warning if this is a recurring pattern.

### "Pod crashed mid-scan, session stuck in `pairing`"

1. `DELETE /api/v1/whatsapp/accounts/{id}/qr/sessions/{sessionId}` — flips status to `disconnected`. Then start a fresh session.
2. Redis owner key auto-expires after 30 s (heartbeat TTL). Delete it manually if urgent: `redis-cli DEL qr:owner:<accountId>`.

### "User reports old messages appearing"

Baileys replays the last N messages on reconnect. Expected behavior — the ai-worker's inbound dedupe on `wamid` should skip duplicates. If duplicates ARE landing in `messages`, check `persist_inbound.py`'s dedupe path.

---

## Emergency: force-relog a number

Wipes the auth store server-side without user action. Use when a session is
irrecoverably corrupted and the user can be prompted to rescan.

```
POST /api/v1/whatsapp/accounts/{id}/qr/logout
```

This publishes a `logout` control command to the gateway, which closes the WS
and truncates `wa_qr_credentials` + `wa_qr_keys` for that account. The next
session-start POST will produce a fresh QR.

## Emergency: shut off the QR channel entirely

Set `ENABLE_QR_CHANNEL=false` on the api pods and restart. All QR endpoints
404 immediately. Existing paired sessions continue running in the gateway (they
process inbound + outbound), but no new pairings are possible and users can't
disconnect through the UI. To also stop existing sessions, scale the gateway
deployment to 0 replicas — the SIGTERM handler closes every socket cleanly.

## Escalation

- Persistent pod OOM → bump `NODE_OPTIONS=--max-old-space-size=1024` on the gateway; ~50 MB per session, watch for creep past 200 sessions per pod.
- Baileys pair success drops to 0 across all pods → upstream protocol change; pin to a known-good version and open a Baileys issue.
- If Baileys stability degrades at scale, the fallback plan is a `whatsmeow`/`neonize` sidecar — see the design decision block in `TASKS-WHATSAPP-QR.md`.
