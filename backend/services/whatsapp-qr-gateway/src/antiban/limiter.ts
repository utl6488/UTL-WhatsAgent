// Anti-ban middleware for outbound sends.
//
// Two guards + one behavioral tweak:
//
//   1. Warmup ramp: number-age gates a daily quota (20 → 60 → 200 → 500 msg/day).
//   2. Per-second token bucket: never exceed 1 outbound message per second per number.
//   3. Presence simulation: before each send, emit `composing` for a jittered
//      500–1500 ms then `paused`, so we look less robotic.
//
// All Redis-backed so decisions survive pod restarts and shard-hops. If Redis is
// down we fall OPEN (allow) rather than blocking a paying tenant on infra failure —
// the ban signal is a statistical hint, not a hard guarantee.

import type Redis from "ioredis";

const SECOND_BUCKET_TTL_SECONDS = 2;
const DAILY_BUCKET_TTL_SECONDS = 26 * 60 * 60; // day + 2h slack for tz edges

export type RateDenyReason =
  | "warmup_daily_cap"
  | "per_second_cap"
  | null;

export interface WarmupTier {
  /** Inclusive lower bound of days-since-paired. */
  minDays: number;
  /** Messages allowed in a rolling 24h window. */
  dailyCap: number;
}

export const DEFAULT_WARMUP_TIERS: WarmupTier[] = [
  { minDays: 0, dailyCap: 20 },
  { minDays: 8, dailyCap: 60 },
  { minDays: 15, dailyCap: 200 },
  { minDays: 29, dailyCap: 500 },
];

export interface AntiBanConfig {
  warmupTiers?: WarmupTier[];
  /** Enable the presence tick before every send. Off for tests. */
  presenceSimulation?: boolean;
}

export interface OutboundLimitDecision {
  allowed: boolean;
  reason: RateDenyReason;
  /** Current daily counter after this call (post-increment on allow). */
  dailyCount: number;
  dailyCap: number;
}

function dailyKey(accountId: string): string {
  const day = new Date().toISOString().slice(0, 10);
  return `qr:send:daily:${accountId}:${day}`;
}

function secondKey(accountId: string): string {
  return `qr:send:sec:${accountId}`;
}

function pickTier(daysSincePaired: number, tiers: WarmupTier[]): WarmupTier {
  // Highest tier whose `minDays` <= daysSincePaired.
  let best = tiers[0];
  for (const tier of tiers) {
    if (daysSincePaired >= tier.minDays && tier.minDays >= best.minDays) {
      best = tier;
    }
  }
  return best;
}

export class OutboundLimiter {
  private readonly tiers: WarmupTier[];

  constructor(
    private readonly redis: Redis,
    config: AntiBanConfig = {},
  ) {
    this.tiers = config.warmupTiers ?? DEFAULT_WARMUP_TIERS;
  }

  /**
   * Reserve one send slot for `accountId`. Callers use the returned `allowed`
   * flag; on false, `reason` says why. Redis unreachable → fall open.
   */
  async reserve(args: {
    accountId: string;
    daysSincePaired: number;
  }): Promise<OutboundLimitDecision> {
    const { accountId, daysSincePaired } = args;
    const tier = pickTier(daysSincePaired, this.tiers);

    try {
      // Per-second bucket first — cheapest reject.
      const perSecond = await this.redis.incr(secondKey(accountId));
      if (perSecond === 1) {
        await this.redis.expire(secondKey(accountId), SECOND_BUCKET_TTL_SECONDS);
      }
      if (perSecond > 1) {
        // Roll back so we don't over-count the sub-second retry.
        await this.redis.decr(secondKey(accountId));
        return {
          allowed: false,
          reason: "per_second_cap",
          dailyCount: 0,
          dailyCap: tier.dailyCap,
        };
      }

      // Daily bucket.
      const dailyCount = await this.redis.incr(dailyKey(accountId));
      if (dailyCount === 1) {
        await this.redis.expire(dailyKey(accountId), DAILY_BUCKET_TTL_SECONDS);
      }
      if (dailyCount > tier.dailyCap) {
        // Do not decrement; leaving the counter above cap keeps future calls
        // rejecting for the day. The extra count is cosmetic.
        return {
          allowed: false,
          reason: "warmup_daily_cap",
          dailyCount,
          dailyCap: tier.dailyCap,
        };
      }

      return {
        allowed: true,
        reason: null,
        dailyCount,
        dailyCap: tier.dailyCap,
      };
    } catch {
      // Fail open — Redis outage should not block sends. Metrics + Sentry
      // catch the underlying issue.
      return {
        allowed: true,
        reason: null,
        dailyCount: 0,
        dailyCap: tier.dailyCap,
      };
    }
  }
}

/**
 * Days elapsed between `pairedAt` (may be null for never-paired accounts) and
 * now, floored. Never-paired returns 0 (locks the account into the strictest
 * tier — safe default).
 */
export function daysSince(pairedAt: Date | null): number {
  if (!pairedAt) return 0;
  const ms = Date.now() - pairedAt.getTime();
  return Math.max(0, Math.floor(ms / (24 * 60 * 60 * 1000)));
}

/**
 * Emit `composing` then `paused` before returning. Timing is jittered to make
 * bulk sends look less mechanical. Errors are swallowed — presence is best-effort.
 */
export async function simulatePresence(
  send: (state: "composing" | "paused") => Promise<unknown>,
): Promise<void> {
  const composingMs = 500 + Math.floor(Math.random() * 1000);
  try {
    await send("composing");
  } catch {
    // fall through
  }
  await new Promise((resolve) => setTimeout(resolve, composingMs));
  try {
    await send("paused");
  } catch {
    // fall through
  }
}
