# Running Jaeger locally

The full observability stack runs from `backend/infra/compose/docker-compose.yml`.

## Boot

```
cd backend
make dev
```

That brings up postgres, redis, rabbitmq, qdrant, minio, plus the observability
lane: otel-collector, jaeger, prometheus, grafana. Wait until every service is
`healthy` in `docker compose ps`.

## Open the UIs

- **Jaeger:** http://localhost:16686 — pick the `Service` dropdown; `utl-api`,
  `utl-ai-worker`, and `utl-whatsapp-gateway` appear once each service has
  emitted at least one span.
- **Grafana:** http://localhost:3001 — user `admin`, password `admin`. The
  three provisioned dashboards live under **Dashboards → UTL**.
- **Prometheus:** http://localhost:9090 — for ad-hoc PromQL and the
  **Alerts** tab.

## Turning OTel on

The Python services default to OTel *off* so the unit-test suite doesn't try to
dial the collector. In dev compose the env is already set:

```
ENABLE_OTEL=1
ENABLE_METRICS=1
```

If you're running `uv run python -m app.main` directly (no compose), export
those two plus `OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:4318` before
starting the process.

## Emitting a test trace

The fastest end-to-end check:

```
curl -X POST http://localhost:8080/webhook -H content-type: application/json \
  -H 'x-hub-signature-256: sha256=<hmac>' \
  --data-binary @backend/services/whatsapp-gateway/src/routes/__fixtures__/text.json
```

Open Jaeger, service `utl-whatsapp-gateway`, operation `POST /webhook`. Click
the trace — you should see spans propagate through rabbit → `utl-ai-worker`
→ rabbit → back to the gateway. If the chain breaks somewhere, that service
is missing the AMQP header extraction (see `utl_shared.observability.propagation`).

## Turning it off

Set `ENABLE_OTEL=0` per-service or shut down the observability lane:

```
docker compose stop otel-collector jaeger prometheus grafana
```
