"use client";

import { create } from "zustand";

// ---------------------------------------------------------------------------
// Socket connection status store
// ---------------------------------------------------------------------------

export type SocketStatus = "connecting" | "open" | "closed" | "error";

interface SocketState {
  status: SocketStatus;
  lastError?: string;
}

interface SocketActions {
  setStatus: (status: SocketStatus) => void;
  setError: (error: string) => void;
}

export const useSocketStore = create<SocketState & SocketActions>()((set) => ({
  status: "closed",
  lastError: undefined,

  setStatus: (status) => set({ status, lastError: status === "open" ? undefined : undefined }),
  setError: (error) => set({ status: "error", lastError: error }),
}));
