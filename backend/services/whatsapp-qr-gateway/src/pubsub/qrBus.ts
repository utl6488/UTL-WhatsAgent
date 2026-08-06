// Redis pub/sub bridge for QR-pairing sessions.
//
// Wire format mirrors qr_bus.py exactly — do not change JSON key names without
// also updating the Python dataclasses in utl_shared/messaging/qr_bus.py.
//
// Event channel:   qr:session:{sessionId}
// Control channel: qr:control

import type Redis from "ioredis";

/** Event types published on the session channel. */
export type QrEventType = "qr" | "paired" | "closed" | "error";

/** Control command types published by the API on qr:control. */
export type QrControlType = "start" | "stop" | "logout";

/** JSON shape of events on qr:session:{sessionId}. Matches QrEvent.to_json(). */
export interface QrEventFrame {
  session_id: string;
  type: QrEventType;
  payload: Record<string, unknown>;
  created_at: string;
}

/** JSON shape of commands on qr:control. Matches QrControlCommand.to_json(). */
export interface QrControlFrame {
  type: QrControlType;
  whatsapp_account_id: string;
  session_id: string | null;
  company_id: string | null;
  created_at: string;
}

const CONTROL_CHANNEL = "qr:control";

function sessionChannel(sessionId: string): string {
  return `qr:session:${sessionId}`;
}

function nowIso(): string {
  return new Date().toISOString();
}

export class RedisQrBus {
  // The subscriber connection must be dedicated — ioredis moves the connection
  // into subscriber mode after the first subscribe(), so we can't reuse pub conn.
  private readonly subClient: Redis;
  private readonly pubClient: Redis;

  constructor(pubClient: Redis, subClient: Redis) {
    this.pubClient = pubClient;
    this.subClient = subClient;
  }

  /** Publish an event frame to the session channel. */
  async publishEvent(
    sessionId: string,
    type: QrEventType,
    payload: Record<string, unknown>,
  ): Promise<void> {
    const frame: QrEventFrame = {
      session_id: sessionId,
      type,
      payload,
      created_at: nowIso(),
    };
    await this.pubClient.publish(sessionChannel(sessionId), JSON.stringify(frame));
  }

  /**
   * Subscribe to qr:control and invoke callback for each command.
   * Returns an async function that unsubscribes and stops delivery.
   */
  subscribeControl(callback: (cmd: QrControlFrame) => void): () => Promise<void> {
    void this.subClient.subscribe(CONTROL_CHANNEL);

    const handler = (_channel: string, message: string): void => {
      let parsed: unknown;
      try {
        parsed = JSON.parse(message);
      } catch {
        return;
      }
      if (!isQrControlFrame(parsed)) return;
      callback(parsed);
    };

    this.subClient.on("message", handler);

    return async (): Promise<void> => {
      this.subClient.off("message", handler);
      await this.subClient.unsubscribe(CONTROL_CHANNEL);
    };
  }
}

function isQrControlFrame(v: unknown): v is QrControlFrame {
  if (!v || typeof v !== "object") return false;
  const obj = v as Record<string, unknown>;
  return (
    typeof obj["type"] === "string" &&
    typeof obj["whatsapp_account_id"] === "string"
  );
}
