// Postgres-backed AccountResolver.
//
// Looks up `phone_number_id → (company_id, whatsapp_account_id, verify_token)` from
// the `whatsapp_accounts` table. Cached in-memory with a short TTL — this table changes
// rarely, and every webhook needs a lookup.

import type { Pool } from "pg";

import type { AccountResolver } from "./normalizer.js";

export interface AccountRow {
  companyId: string;
  whatsappAccountId: string;
  verifyToken: string;
}

interface CacheEntry {
  value: AccountRow | null;
  expiresAt: number;
}

export class PgAccountResolver implements AccountResolver {
  private readonly cache = new Map<string, CacheEntry>();

  constructor(
    private readonly pool: Pool,
    private readonly ttlMs = 30_000,
  ) {}

  async resolve(phoneNumberId: string): Promise<AccountRow | null> {
    const cached = this.cache.get(phoneNumberId);
    const now = Date.now();
    if (cached && cached.expiresAt > now) {
      return cached.value;
    }

    const rows = await this.pool.query<{
      id: string;
      company_id: string;
      webhook_verify_token: string;
    }>(
      `SELECT id, company_id, webhook_verify_token
         FROM whatsapp_accounts
        WHERE phone_number_id = $1
          AND deleted_at IS NULL
        LIMIT 1`,
      [phoneNumberId],
    );

    const row = rows.rows[0];
    const value: AccountRow | null = row
      ? {
          companyId: row.company_id,
          whatsappAccountId: row.id,
          verifyToken: row.webhook_verify_token,
        }
      : null;

    this.cache.set(phoneNumberId, { value, expiresAt: now + this.ttlMs });
    return value;
  }

  /** Test / admin hook: drop the cache after a rotation. */
  invalidate(phoneNumberId?: string): void {
    if (phoneNumberId) this.cache.delete(phoneNumberId);
    else this.cache.clear();
  }
}
