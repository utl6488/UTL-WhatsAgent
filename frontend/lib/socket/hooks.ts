"use client";

import { useEffect, useCallback, useRef } from "react";
import { getSocket } from "./client";
import type { ServerToClientEvents, ClientToServerEvents } from "./events";
import { useSocketStore } from "@/stores/socket.store";

// ---------------------------------------------------------------------------
// useSocketEvent — subscribe to a server→client event, auto-cleanup
// ---------------------------------------------------------------------------

type EventName = keyof ServerToClientEvents;
type EventHandler<E extends EventName> = ServerToClientEvents[E];

export function useSocketEvent<E extends EventName>(
  event: E,
  handler: EventHandler<E>
) {
  const handlerRef = useRef(handler);

  useEffect(() => {
    handlerRef.current = handler;
  });

  useEffect(() => {
    const socket = getSocket();
    if (!socket) return;

    const wrapper = (...args: unknown[]) => {
      (handlerRef.current as (...a: unknown[]) => void)(...args);
    };

    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    (socket as any).on(event, wrapper);

    return () => {
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      (socket as any).off(event, wrapper);
    };
  }, [event]);
}

// ---------------------------------------------------------------------------
// useSocketEmit — returns a typed emit function
// ---------------------------------------------------------------------------

type EmitEvent = keyof ClientToServerEvents;
type EmitPayload<E extends EmitEvent> = Parameters<ClientToServerEvents[E]>[0];

export function useSocketEmit() {
  const emit = useCallback(
    <E extends EmitEvent>(event: E, payload: EmitPayload<E>) => {
      const socket = getSocket();
      if (!socket?.connected) return;
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      (socket as any).emit(event, payload);
    },
    []
  );

  return emit;
}

// ---------------------------------------------------------------------------
// useSocketStatus — connection status from the socket store
// ---------------------------------------------------------------------------

export function useSocketStatus() {
  const status = useSocketStore((s) => s.status);
  const lastError = useSocketStore((s) => s.lastError);
  return { status, lastError };
}
