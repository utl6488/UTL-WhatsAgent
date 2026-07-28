# Runbooks

Index of on-call runbooks. Each page is one incident category, one page,
concrete steps only.

## SLO alerts

- [Webhook latency burn](slo-webhook-latency.md) — `/webhook` p95 above 500 ms
- [AI worker latency burn](ai-worker-latency.md) — pipeline p95 above 5 s
- [DLQ growth](dlq-growth.md) — any `.dlq` queue growing over 10 min

## Operational

- [Running Jaeger locally](jaeger-locally.md) — how to inspect traces during dev

## Security

- [Security incident](security-incident.md) — secret leak / new CVE / suspected breach

## Escalation

1. Acknowledge the page in your incident channel within 5 min.
2. Post `investigating <alert>` in `#utl-oncall` so silent-mode isn't confused
   with unattended.
3. If a customer-facing SLO is burning, raise incident severity in the
   incident tool before starting work.
4. On resolution: post a mortem in `#utl-post-mortems` within 48 h. Reference
   the alert URL, root cause, remediation, and any missing runbook step you
   had to figure out live (that's a PR to file against this directory).
