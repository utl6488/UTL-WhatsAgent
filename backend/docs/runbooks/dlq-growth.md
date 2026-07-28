# Alert — DLQ growing

**Alert:** `DlqGrowingSustained`
**Fires when:** any `.dlq` queue has grown in the last 10 min.

DLQ growth means a consumer has permanently rejected messages (`nack`
without requeue). Every DLQ message is a customer-facing miss: an inbound
webhook that never got a reply, an outbound send that never reached Meta.

## First 3 minutes

1. Grafana → **WhatsApp Message Flow** → "DLQ backlog". Confirm which queue.
2. Peek at the top DLQ message via RabbitMQ management UI
   (http://localhost:15672, user `guest` / pass `guest` in dev). Note the
   `x-first-death-reason` and `x-death` headers on the message — those tell
   you which consumer rejected it and why.
3. Check the failing consumer's logs for the corresponding `correlation_id`
   (present in every canonical log line). The Sentry issue for that same
   correlation-id will have the stack trace if OTel is on in prod.

## Common causes

| Failing queue | Consumer | Common cause | Fix |
|---|---|---|---|
| `whatsapp.inbound.ai.dlq` | ai-worker | Malformed envelope from a gateway version skew | Roll the gateway or bump `schema_version` handling in ai-worker |
| `whatsapp.status.dlq` | ai-worker | Unknown status enum value from Meta | Add the enum to `MessageStatus`; drain the DLQ |
| `whatsapp.outbound.dlq` | whatsapp-gateway outbound consumer | Meta 4xx (bad token / permission) | Check `whatsapp_accounts.access_token_encrypted` freshness |
| `kb.ingest.dlq` | ai-worker | Corrupt or oversized document | Delete the source `kb_documents` row + object; re-upload |

## Draining

Only drain after you've identified the root cause AND fixed it — otherwise
you'll lose the evidence.

```bash
docker compose exec rabbitmq rabbitmqadmin \
  delete queue name=whatsapp.inbound.ai.dlq
docker compose exec rabbitmq rabbitmqadmin \
  declare queue name=whatsapp.inbound.ai.dlq durable=true
```

If you need to *replay*, use the DLX shovel definition (staging + prod only —
not in dev). See `backend/infra/rabbitmq/definitions.json` for the shovel
config.

## Escalation

- **DLQ > 1 000 messages** in any queue: page platform on-call. That's a
  meaningful customer-impact event.
- **DLQ growth + unable to identify root cause in 30 min**: escalate.
