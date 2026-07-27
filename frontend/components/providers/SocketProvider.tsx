"use client";

import { useEffect, useRef } from "react";
import { connectSocket, disconnectSocket, getSocket } from "@/lib/socket/client";
import { useSocketStore } from "@/stores/socket.store";
import { useAuthStore } from "@/stores/auth.store";
import { useTenantStore, onTenantSwitch } from "@/stores/tenant.store";

interface SocketProviderProps {
  children: React.ReactNode;
}

/**
 * SocketProvider manages the Socket.IO lifecycle for the dashboard.
 * - Connects on mount with socket auth token
 * - Joins company/user rooms
 * - Reconnects on tenant switch
 * - Gracefully fails if no auth token (dev preview)
 */
export function SocketProvider({ children }: SocketProviderProps) {
  const setStatus = useSocketStore((s) => s.setStatus);
  const setError = useSocketStore((s) => s.setError);
  const user = useAuthStore((s) => s.user);
  const currentCompanyId = useTenantStore((s) => s.currentCompanyId);
  const connectingRef = useRef(false);

  useEffect(() => {
    let mounted = true;

    async function initSocket() {
      if (connectingRef.current) return;
      connectingRef.current = true;

      try {
        setStatus("connecting");

        // Fetch socket auth token — gracefully fail if no auth
        const res = await fetch("/api/socket-auth");
        if (!res.ok) {
          // No auth token — socket is optional in dev mode
          setStatus("closed");
          connectingRef.current = false;
          return;
        }

        const { token } = await res.json();
        if (!token || !mounted) {
          setStatus("closed");
          connectingRef.current = false;
          return;
        }

        const socket = connectSocket(token);

        socket.on("connect", () => {
          if (!mounted) return;
          setStatus("open");

          // Join rooms — use raw emit for room join (not part of typed events)
          if (currentCompanyId) {
            // eslint-disable-next-line @typescript-eslint/no-explicit-any
            (socket as any).emit("room:join", { room: `company:${currentCompanyId}` });
          }
          if (user?.id) {
            // eslint-disable-next-line @typescript-eslint/no-explicit-any
            (socket as any).emit("room:join", { room: `user:${user.id}` });
          }
        });

        socket.on("disconnect", () => {
          if (!mounted) return;
          setStatus("closed");
        });

        socket.on("connect_error", (err) => {
          if (!mounted) return;
          setError(err.message || "Connection failed");
        });
      } catch {
        // Socket connection is optional — don't crash the app
        if (mounted) {
          setStatus("closed");
        }
      } finally {
        connectingRef.current = false;
      }
    }

    initSocket();

    // Reconnect when tenant switches
    const unsubscribe = onTenantSwitch(() => {
      disconnectSocket();
      connectingRef.current = false;
      initSocket();
    });

    return () => {
      mounted = false;
      unsubscribe();
      disconnectSocket();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user?.id, currentCompanyId]);

  return <>{children}</>;
}
