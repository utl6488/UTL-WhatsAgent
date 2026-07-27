// ---------------------------------------------------------------------------
// Socket.IO client singleton with exponential backoff reconnect
// ---------------------------------------------------------------------------

import { io, type Socket } from "socket.io-client";
import type { ServerToClientEvents, ClientToServerEvents } from "./events";

export type TypedSocket = Socket<ServerToClientEvents, ClientToServerEvents>;

const SOCKET_URL = process.env.NEXT_PUBLIC_SOCKET_URL || "";

let socket: TypedSocket | null = null;

/**
 * Get the current socket instance. Returns null if not connected.
 */
export function getSocket(): TypedSocket | null {
  return socket;
}

/**
 * Connect the socket with the provided auth token.
 * Uses exponential backoff: 1s → 2s → 4s → … → 30s (max 10 attempts).
 */
export function connectSocket(token: string): TypedSocket {
  // Reuse existing connected socket
  if (socket?.connected) {
    return socket;
  }

  // Disconnect any stale instance
  if (socket) {
    socket.disconnect();
    socket = null;
  }

  socket = io(SOCKET_URL, {
    auth: { token },
    transports: ["websocket", "polling"],
    reconnection: true,
    reconnectionAttempts: 10,
    reconnectionDelay: 1000,
    reconnectionDelayMax: 30000,
    randomizationFactor: 0.5,
    autoConnect: true,
  }) as TypedSocket;

  return socket;
}

/**
 * Disconnect and destroy the socket instance.
 */
export function disconnectSocket(): void {
  if (socket) {
    socket.disconnect();
    socket = null;
  }
}
