# SLO — AI worker end-to-end latency

**Alert:** `AIWorkerEndToEndLatencyBurn`
**SLO:** 99 % of inbound-message pipeline runs complete in under 5 s (LLM
included) over the trailing 30 days.
**Fires when:** p95 pipeline latency > 5 s on BOTH the 5 min and 1 h windows.

## First 3 minutes

1. Grafana → **AI Worker — Pipeline + LLM** → "Pipeline p50/p95/p99". Which
   percentile is drifting?
2. Same dashboard → "LLM cost — cumulative $". A spike here often correlates
   with a stuck retry loop against a degraded provider.
3. Same dashboard → "Budget guard trips / s". If daily / monthly caps are
   tripping, upstream users are seeing fallback replies — that's a customer
   issue on top of the latency one.

## Common causes

| Symptom | Likely cause | Fix |
|---|---|---|
| p95 doubled, cost unchanged | Semantic-cache hit rate collapsed (KB change or prompt-version invalidation) | Check Redis `SEMANTIC_CACHE_HITS` counter; consider preheating |
| p95 doubled, cost also doubled | LLM provider slow — router is falling back after timeout | Check the model in `AiConfig.default_provider`; force fallback via `PATCH /ai/config` |
| p99 spiky, p50 flat | Long-tail on a few tenants with huge KB queries | Check top offenders via `/analytics/llm-cost?group_by=model` per company |
| Latency + high Postgres load | `messages` table growing without partition | Confirm Phase-13 partition-roll job is running; hand-run if needed |

## Escalation

- **Budget guard tripping for > 10 % of tenants**: page platform on-call.
- **Sustained > 1 h**: raise incident; users are getting fallback replies.
