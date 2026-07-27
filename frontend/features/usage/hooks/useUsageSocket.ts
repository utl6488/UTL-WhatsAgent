"use client";

import { useState, useRef, useCallback } from "react";
import { useSocketEvent } from "@/lib/socket/hooks";
import { SOCKET_EVENTS, type UsageTickPayload } from "@/lib/socket/events";

const THROTTLE_MS = 2000;

export interface LiveUsageData {
  tokens: number;
  cost: number;
}

/**
 * Listens to the `usage:tick` socket event for a live token counter.
 * Throttled to prevent excessive re-renders.
 */
export function useUsageSocket() {
  const [liveUsage, setLiveUsage] = useState<LiveUsageData>({
    tokens: 0,
    cost: 0,
  });
  const lastUpdateRef = useRef<number>(0);
  const pendingRef = useRef<UsageTickPayload | null>(null);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const applyUpdate = useCallback((payload: UsageTickPayload) => {
    setLiveUsage((prev) => ({
      tokens: prev.tokens + payload.tokens,
      cost: prev.cost + payload.cost,
    }));
    lastUpdateRef.current = Date.now();
  }, []);

  useSocketEvent(SOCKET_EVENTS.USAGE_TICK, (payload: UsageTickPayload) => {
    const now = Date.now();
    const elapsed = now - lastUpdateRef.current;

    if (elapsed >= THROTTLE_MS) {
      // Apply immediately
      applyUpdate(payload);
    } else {
      // Throttle: accumulate and schedule
      pendingRef.current = {
        tokens:
          (pendingRef.current?.tokens ?? 0) + payload.tokens,
        cost: (pendingRef.current?.cost ?? 0) + payload.cost,
      };

      if (!timerRef.current) {
        timerRef.current = setTimeout(() => {
          if (pendingRef.current) {
            applyUpdate(pendingRef.current);
            pendingRef.current = null;
          }
          timerRef.current = null;
        }, THROTTLE_MS - elapsed);
      }
    }
  });

  const resetLiveUsage = useCallback(() => {
    setLiveUsage({ tokens: 0, cost: 0 });
  }, []);

  return { liveUsage, resetLiveUsage };
}
