# Load tests

## `k6-webhook.js`

Drives the `/webhook` ingress at the Phase 14 SLO target (500 rps for 5 min,
p95 < 500 ms, error rate < 1 %). k6 signs each request with the real HMAC so it
passes the gateway's Meta-signature check.

### Prerequisites

- `k6` (>= 0.50) — `brew install k6` / `apt install k6` / [installer](https://k6.io/docs/get-started/installation/).
- A running stack: either `make dev` locally, a staging deploy, or a canary env.
- The gateway's `META_APP_SECRET` — must match the one the target's using.
- A `phone_number_id` that the target's DB already has a `whatsapp_accounts` row for
  (otherwise every request drops into the "unresolved phone" path and never
  publishes to Rabbit — which will pass the SLO but tell you nothing).

### Run

```bash
k6 run tests/load/k6-webhook.js \
  -e TARGET_URL=http://localhost:8080 \
  -e META_APP_SECRET="$META_APP_SECRET" \
  -e PHONE_NUMBER_ID="$PHONE_NUMBER_ID"
```

Override for a quick smoke:

```bash
# 60s smoke at 50 rps
k6 run tests/load/k6-webhook.js \
  -e TARGET_URL=http://localhost:8080 \
  -e META_APP_SECRET="$META_APP_SECRET" \
  -e PHONE_NUMBER_ID="$PHONE_NUMBER_ID" \
  -e TARGET_RPS=50 \
  -e DURATION=60s
```

### Interpreting results

The thresholds abort the run on failure — a green run means both `http_req_duration
p95 < 500ms` and `http_req_failed < 1%` held for the entire window. Also verify
in a separate terminal:

1. `docker compose exec rabbitmq rabbitmqctl list_queues name messages | grep dlq`
   — every `.dlq` should stay at 0.
2. Grafana → **WhatsApp Message Flow** dashboard — the webhook latency panel
   should trace under the 500 ms line.

If the run fails, jump to `backend/docs/runbooks/slo-webhook-latency.md`.
