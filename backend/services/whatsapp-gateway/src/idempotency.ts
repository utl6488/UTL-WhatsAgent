// Webhook idempotency ledger backed by Postgres `webhook_events`.
//
// Contract: `record(externalId, payload)` returns:
//   - `{ fresh: true }` if this is the first time we've seen the id.
//   - `{ fresh: false }` if the row already exists (duplicate delivery).
//
// The insert uses `ON CONFLICT (source, external_id) DO NOTHING`, so we can distinguish
// with a single round trip via the `xmax = 0` check (Postgres-specific but battle-tested).

import type { Pool } from "pg";

export interface IdempotencyRecordResult {
  fresh: boolean;
}

export class WebhookIdempotencyLedger {
  constructor(private readonly pool: Pool) {}

  async record({
    source,
    externalId,
    payload,
  }: {
    source: string;
    externalId: string;
    payload: unknown;
  }): Promise<IdempotencyRecordResult> {
    const result = await this.pool.query<{ fresh: boolean }>(
      `
      INSERT INTO webhook_events (source, external_id, payload, status)
      VALUES ($1::webhook_source, $2, $3::jsonb, 'received'::webhook_status)
      ON CONFLICT (source, external_id) DO NOTHING
      RETURNING (xmax = 0) AS fresh
      `,
      [source, externalId, JSON.stringify(payload)],
    );
    if (result.rows.length === 0) return { fresh: false };
    return { fresh: Boolean(result.rows[0]?.fresh) };
  }

  async markProcessed(source: string, externalId: string): Promise<void> {
    await this.pool.query(
      `UPDATE webhook_events
         SET processed_at = now(), status = 'processed'::webhook_status
       WHERE source = $1::webhook_source AND external_id = $2`,
      [source, externalId],
    );
  }

  async markFailed(source: string, externalId: string, error: string): Promise<void> {
    await this.pool.query(
      `UPDATE webhook_events
         SET processed_at = now(), status = 'failed'::webhook_status, error = $3
       WHERE source = $1::webhook_source AND external_id = $2`,
      [source, externalId, error.slice(0, 2048)],
    );
  }
}
