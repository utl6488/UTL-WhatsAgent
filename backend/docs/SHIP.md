# Ship checklist

The bullet list in `backend/TASKS.md` "Ship Checklist" is the *what*. This doc
is the *how*: exact commands and the order to run them.

Treat this as a checklist you literally tick off in a release-day incident
channel. Don't skip a step because "it always works" — the reason for the
checklist is so it always works.

---

## 0. Pre-flight

- [ ] Nobody else is mid-deploy — check the release channel.
- [ ] Working tree matches `main`:
      ```
      git fetch origin
      git status                       # clean
      git log HEAD..origin/main --oneline   # empty
      ```
- [ ] All CI checks green on `main` — GitHub Actions "backend" + "security"
      both showing ✅ on the tip commit.

## 1. Verify code state locally

- [ ] `cd backend && make test` — 277+ tests, all green
- [ ] `make lint` — ruff + black clean across all packages
- [ ] `make typecheck` — mypy strict across shared-python
- [ ] `cd services/whatsapp-gateway && npm test && npm run typecheck` — Node
      side also green

If ANY of these fails, stop. Fix on `main` before proceeding.

## 2. Build + push images

We build three images: `api`, `whatsapp-gateway`, `ai-worker`. Registry URL
lives in the ops repo, not here — replace `$REGISTRY` below with the real one
from your deploy env.

```bash
cd backend
export TAG=$(git rev-parse --short HEAD)

docker build -t $REGISTRY/utl-api:$TAG            -f infra/docker/Dockerfile.api          ..
docker build -t $REGISTRY/utl-whatsapp-gateway:$TAG -f infra/docker/Dockerfile.gateway    ..
docker build -t $REGISTRY/utl-ai-worker:$TAG      -f infra/docker/Dockerfile.ai-worker   ..

docker push $REGISTRY/utl-api:$TAG
docker push $REGISTRY/utl-whatsapp-gateway:$TAG
docker push $REGISTRY/utl-ai-worker:$TAG
```

- [ ] All three tags pushed. Verify in the registry UI.

## 3. Migrations

Migrations are forward-only. `0011_billing_and_analytics` is idempotent (the
`INSERT ... WHERE NOT EXISTS` free-plan backfill won't duplicate rows on
re-run), but earlier migrations should already be at `head` on staging.

```bash
# From an environment with STAGING DATABASE_URL set:
cd backend
uv run alembic upgrade head
uv run alembic current    # confirm: 0011_billing_and_analytics (head)
```

- [ ] Staging DB shows `0011_billing_and_analytics (head)`
- [ ] `SELECT COUNT(*) FROM subscriptions WHERE status = 'active';` matches
      `SELECT COUNT(*) FROM companies;` (Phase 12 backfill sanity check)

## 4. Deploy to staging

Deploy mechanism depends on target (compose / k8s / your orchestrator). Whatever
it is, the ordering matters:

1. `api` first — this owns the schema, and the ai-worker + gateway both depend
   on the schema being current.
2. `ai-worker` and `whatsapp-gateway` in either order — they consume queues,
   not the API directly.

- [ ] `api` deployed. `/healthz` returns `{"status":"ok"}` at the staging URL.
- [ ] `/readyz` returns 200.
- [ ] `ai-worker` deployed. Check logs — expect `worker.ready`.
- [ ] `whatsapp-gateway` deployed. Check `/healthz` on port 8080.

## 5. Smoke test on staging

```bash
export STAGING_API=https://api-staging.utl.example.com
export STAGING_GW=https://gw-staging.utl.example.com

# 1. Auth works
curl -sS $STAGING_API/healthz | jq .

# 2. Rate limit is on (should get 429 after N requests). Use a valid token.
for i in {1..100}; do
  curl -sS -o /dev/null -w "%{http_code}\n" \
    -H "Authorization: Bearer $STAGING_TOKEN" \
    $STAGING_API/api/v1/companies/current
done | sort | uniq -c
# Expect a mix of 200 and 429 once you cross plan.api_rpm.

# 3. Webhook signature verification works
BODY='{"entry":[]}'
SIG=$(printf %s "$BODY" | openssl dgst -sha256 -hmac "$STAGING_META_APP_SECRET" | awk '{print $2}')
curl -sS -X POST $STAGING_GW/webhook \
  -H "Content-Type: application/json" \
  -H "X-Hub-Signature-256: sha256=$SIG" \
  --data "$BODY"

# 4. /metrics scrape works on all three services
curl -sS $STAGING_API/metrics | head
curl -sS $STAGING_GW/metrics  | head
# (ai-worker /metrics is only on the pod's port 9464; scrape via Prometheus dashboard.)

# 5. Grafana dashboards render — visual check
open https://grafana-staging.utl.example.com
# Expect the three UTL/ dashboards to load with data (not "No data").
```

- [ ] All 5 smoke checks pass

## 6. Load test on staging

```bash
k6 run backend/tests/load/k6-webhook.js \
  -e TARGET_URL=$STAGING_GW \
  -e META_APP_SECRET=$STAGING_META_APP_SECRET \
  -e PHONE_NUMBER_ID=$STAGING_PHONE_NUMBER_ID
```

- [ ] k6 reports `http_req_duration ... p(95)<500ms` — green
- [ ] `http_req_failed rate<0.01` — green
- [ ] `rabbitmqctl list_queues` on staging: zero `.dlq` growth during and
      5 min after the run

If any threshold breaks: `backend/docs/runbooks/slo-webhook-latency.md`.

## 7. Runbook review

Before flipping the on-call rotation, confirm every alert has a landing page:

- [ ] Every Prometheus alert in `infra/prometheus/rules/*.yml` has a
      `runbook_url` annotation pointing to a real file under `docs/runbooks/`.
- [ ] Each runbook has been read *out loud* by someone who wasn't the author,
      in the last 30 days. That's the readability check.

## 8. On-call rotation

- [ ] Rotation defined in the on-call tool (PagerDuty / Opsgenie / etc).
- [ ] Every person on rotation has:
  - Read every runbook under `docs/runbooks/`.
  - Prod DB read access.
  - `kubectl` (or compose) access to staging + prod.
  - The `#utl-oncall` and `#utl-security` channels muted-but-monitored.
- [ ] First on-call handover meeting scheduled.

## 9. Promote staging → prod

Only when steps 4–8 are all green.

Repeat step 4's deploy against prod. Repeat step 5's smoke against prod (skip
step 6 on prod — never load-test prod without a maintenance window). Watch
Grafana for the first 15 min post-deploy; roll back if either the webhook or
ai-worker SLO burn rate spikes.

- [ ] `api` prod deploy — `/healthz` green
- [ ] `whatsapp-gateway` prod deploy — `/healthz` green
- [ ] `ai-worker` prod deploy — `worker.ready` in logs
- [ ] 15-min post-deploy watch clean

## 10. Announce

- [ ] Post in `#utl-releases`: version tag + PR list + rollback command.
- [ ] Close the release ticket.

---

## Rollback

If anything goes sideways in step 9:

```bash
# Redeploy the previous image tag. TAG comes from the previous release ticket.
export PREV_TAG=<previous-short-sha>
# Deploy previous tag against each service — same mechanism as step 4.
```

Migrations do NOT auto-rollback — downgrade path exists in every Alembic
migration but has to be run manually and is coordinated with the DB team:

```bash
uv run alembic downgrade -1
```

Only do this if the failure is schema-related. Most rollbacks are code-only.
