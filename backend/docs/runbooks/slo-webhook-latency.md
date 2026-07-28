# SLO — Webhook latency burn

**Alert:** `WebhookLatencyBurnFast`
**SLO:** 99 % of `POST /webhook` responses under 500 ms over the trailing 30 days.
**Fires when:** p95 latency is > 500 ms across BOTH the 5 min and 1 h windows.

## First 3 minutes

1. Look at the Grafana dashboard **WhatsApp Message Flow** → panel
   "Webhook p95 latency". Confirm the alert is real and not a scrape gap.
2. Check `rabbitmq_queue_messages{queue="whatsapp.inbound.ai"}` on the same
   dashboard. If the queue is > 5 000 and growing, the AI worker is the actual
   choke point — jump to [AI worker latency](ai-worker-latency.md).
3. Check `up{job="whatsapp-gateway"}` and pod / container status. If instances
   are churning, you have a boot loop; grab the crash log first.

## Common causes

| Symptom | Likely cause | Fix |
|---|---|---|
| Latency spike + high CPU | Regex or JSON parse in a hot path | Roll back the last webhook-route change |
| Latency spike + normal CPU | Downstream Postgres slow | Check `pg_stat_activity`; kill long queries |
| Latency spike + Meta 5xx replies | Signature-verification loop retrying | Confirm `META_APP_SECRET` matches Meta console |
| Latency drift over hours | Memory leak in Node | Restart the gateway; capture heap-dump for post-mortem |

## Escalation

- **Sustained > 30 min** with no clear cause: page the platform on-call.
- **Data loss suspected** (webhook returned 5xx to Meta and the message wasn't
  queued): follow [DLQ growth](dlq-growth.md) → replay procedure.

## After

- File a PR to add the actual root cause to the table above.
- If the SLO was breached, add a note to the monthly SLO review doc.
