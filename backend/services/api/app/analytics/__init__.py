"""Analytics + rollup services (Phase 12).

`rollups` computes and upserts pre-aggregated counters from the append-only fact
tables (`messages`, `conversations`, `llm_usage`). The scheduled jobs live in
`app.tasks.scheduler`; analytics HTTP routes read from the same rollup tables.
"""
