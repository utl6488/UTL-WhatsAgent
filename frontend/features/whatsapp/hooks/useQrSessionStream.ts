"use client";

import { useEffect, useRef, useState, useCallback } from "react";

export type QrSessionStatus =
  | "idle"
  | "awaiting_scan"
  | "pairing"
  | "connected"
  | "logged_out"
  | "error";

export interface QrSessionState {
  status: QrSessionStatus;
  qrData: string | null;
  displayPhone: string | null;
  displayName: string | null;
  errorMessage: string | null;
  closeReason: string | null;
}

const initialState: QrSessionState = {
  status: "idle",
  qrData: null,
  displayPhone: null,
  displayName: null,
  errorMessage: null,
  closeReason: null,
};

/**
 * SSE consumer for WhatsApp QR session streams.
 * Mirrors the existing conversation SSE consumer pattern.
 */
export function useQrSessionStream(streamUrl: string | null) {
  const [state, setState] = useState<QrSessionState>(initialState);
  const eventSourceRef = useRef<EventSource | null>(null);

  const disconnect = useCallback(() => {
    if (eventSourceRef.current) {
      eventSourceRef.current.close();
      eventSourceRef.current = null;
    }
  }, []);

  const reset = useCallback(() => {
    disconnect();
    setState(initialState);
  }, [disconnect]);

  useEffect(() => {
    if (!streamUrl) {
      // Reset handled via the ref-based approach below
      if (eventSourceRef.current) {
        eventSourceRef.current.close();
        eventSourceRef.current = null;
      }
      setState(initialState); // eslint-disable-line react-hooks/set-state-in-effect -- intentional sync with streamUrl changes
      return;
    }

    const es = new EventSource(streamUrl);
    eventSourceRef.current = es;
    setState((s) => ({ ...s, status: "awaiting_scan" }));

    es.addEventListener("qr", (event) => {
      const frame = JSON.parse(event.data);
      setState((s) => ({
        ...s,
        status: "awaiting_scan",
        qrData: frame.payload?.data ?? null,
      }));
    });

    es.addEventListener("paired", (event) => {
      const frame = JSON.parse(event.data);
      setState((s) => ({
        ...s,
        status: "connected",
        qrData: null,
        displayPhone: frame.payload?.displayPhone ?? null,
        displayName: frame.payload?.displayName ?? null,
      }));
      es.close();
    });

    es.addEventListener("closed", (event) => {
      const frame = JSON.parse(event.data);
      const reason = frame.payload?.reason ?? null;
      setState((s) => ({
        ...s,
        status: reason === "logged_out" ? "logged_out" : "error",
        qrData: null,
        closeReason: reason,
      }));
      es.close();
    });

    es.addEventListener("error", (event) => {
      // SSE spec fires "error" on connection issues too
      if (es.readyState === EventSource.CLOSED) {
        setState((s) => ({
          ...s,
          status: "error",
          qrData: null,
          errorMessage: "Connection lost",
        }));
      } else {
        try {
          const payload = JSON.parse((event as MessageEvent).data);
          setState((s) => ({
            ...s,
            status: "error",
            qrData: null,
            errorMessage: payload.message || "An error occurred",
          }));
        } catch {
          setState((s) => ({
            ...s,
            status: "error",
            qrData: null,
            errorMessage: "Connection error",
          }));
        }
        es.close();
      }
    });

    es.onerror = () => {
      if (es.readyState === EventSource.CLOSED) {
        setState((s) => {
          // Don't overwrite a terminal state
          if (s.status === "connected" || s.status === "logged_out") return s;
          return {
            ...s,
            status: "error",
            qrData: null,
            errorMessage: "Connection lost",
          };
        });
      }
    };

    return () => {
      es.close();
      eventSourceRef.current = null;
    };
  }, [streamUrl]);

  return { ...state, disconnect, reset };
}
