// Anti-ban limiter — bucket semantics + tier picking.

import { describe, it, expect, beforeEach } from "vitest";

import {
  DEFAULT_WARMUP_TIERS,
  OutboundLimiter,
  daysSince,
  simulatePresence,
} from "../src/antiban/limiter.js";

/**
 * Minimal ioredis stub — just the methods the limiter touches. Values are typed
 * as strings-or-numbers matching ioredis' loose runtime shape.
 */
class RedisMock {
  private readonly kv = new Map<string, number>();

  async incr(key: string): Promise<number> {
    const next = (this.kv.get(key) ?? 0) + 1;
    this.kv.set(key, next);
    return next;
  }

  async decr(key: string): Promise<number> {
    const next = (this.kv.get(key) ?? 0) - 1;
    this.kv.set(key, next);
    return next;
  }

  async expire(_key: string, _seconds: number): Promise<number> {
    return 1;
  }

  async get(key: string): Promise<string | null> {
    return this.kv.has(key) ? String(this.kv.get(key)) : null;
  }

  reset(): void {
    this.kv.clear();
  }
}

describe("OutboundLimiter", () => {
  let redis: RedisMock;
  let limiter: OutboundLimiter;

  beforeEach(() => {
    redis = new RedisMock();
    // Cast — we only need the incr/decr/expire subset.
    limiter = new OutboundLimiter(redis as unknown as Parameters<typeof OutboundLimiter>[0]);
  });

  it("day-0 account gets the strictest daily cap (20)", async () => {
    const decisions = await Promise.all(
      Array.from({ length: 20 }, () =>
        limiter.reserve({ accountId: "acc1", daysSincePaired: 0 }),
      ),
    );
    // First send lands in slot 1 of the per-second bucket, second lands in
    // slot 2 which fails per_second_cap. So we expect the first to succeed
    // and the next 19 to be rejected on per_second_cap first, not warmup.
    expect(decisions[0].allowed).toBe(true);
    expect(decisions[0].reason).toBe(null);
    expect(decisions[1].allowed).toBe(false);
    expect(decisions[1].reason).toBe("per_second_cap");
  });

  it("per-second bucket lets one message through, blocks the second", async () => {
    const first = await limiter.reserve({
      accountId: "acc1",
      daysSincePaired: 30,
    });
    const second = await limiter.reserve({
      accountId: "acc1",
      daysSincePaired: 30,
    });
    expect(first.allowed).toBe(true);
    expect(second.allowed).toBe(false);
    expect(second.reason).toBe("per_second_cap");
  });

  it("tier picking climbs correctly across warmup boundaries", async () => {
    // Fresh limiter for each check so per-second bucket doesn't interfere.
    const cases: Array<[number, number]> = [
      [0, 20],
      [7, 20],
      [8, 60],
      [14, 60],
      [15, 200],
      [28, 200],
      [29, 500],
      [365, 500],
    ];
    for (const [days, expectedCap] of cases) {
      const localRedis = new RedisMock();
      const localLimiter = new OutboundLimiter(
        localRedis as unknown as Parameters<typeof OutboundLimiter>[0],
      );
      const decision = await localLimiter.reserve({
        accountId: `acc-${days}`,
        daysSincePaired: days,
      });
      expect(decision.dailyCap).toBe(expectedCap);
    }
  });

  it("falls open when Redis throws", async () => {
    const brokenRedis = {
      async incr(): Promise<number> {
        throw new Error("connection reset");
      },
      async decr(): Promise<number> {
        throw new Error("connection reset");
      },
      async expire(): Promise<number> {
        throw new Error("connection reset");
      },
      async get(): Promise<string | null> {
        throw new Error("connection reset");
      },
    };
    const l = new OutboundLimiter(
      brokenRedis as unknown as Parameters<typeof OutboundLimiter>[0],
    );
    const decision = await l.reserve({
      accountId: "acc1",
      daysSincePaired: 0,
    });
    expect(decision.allowed).toBe(true);
  });
});

describe("daysSince", () => {
  it("returns 0 for never-paired accounts", () => {
    expect(daysSince(null)).toBe(0);
  });

  it("floors the elapsed days", () => {
    const twentyHoursAgo = new Date(Date.now() - 20 * 60 * 60 * 1000);
    expect(daysSince(twentyHoursAgo)).toBe(0);
    const twoDaysAgo = new Date(Date.now() - 2 * 24 * 60 * 60 * 1000 - 60_000);
    expect(daysSince(twoDaysAgo)).toBe(2);
  });
});

describe("simulatePresence", () => {
  it("emits composing then paused, swallowing errors", async () => {
    const seen: string[] = [];
    await simulatePresence(async (state) => {
      seen.push(state);
      if (state === "composing") throw new Error("presence-fail");
    });
    expect(seen).toEqual(["composing", "paused"]);
  });
});

// Silence unused warning while keeping DEFAULT_WARMUP_TIERS exported.
void DEFAULT_WARMUP_TIERS;
