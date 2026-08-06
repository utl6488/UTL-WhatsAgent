// Session manager: owns the in-process map of whatsapp_account_id → Baileys socket.
//
// Each session is owned by exactly one pod; ownership is recorded in Redis with a
// TTL-refreshing heartbeat.  The manager refuses to start a session already owned
// by a different pod.

import { randomUUID } from "node:crypto";

import type { Pool } from "pg";
import type Redis from "ioredis";

import makeWASocket, { DisconnectReason, proto } from "@whiskeysockets/baileys";
import type { ConnectionState, WASocket } from "@whiskeysockets/baileys";
import { Boom } from "@hapi/boom";

import type { StatusUpdate } from "@utl/shared-node";
import { SCHEMA_VERSION } from "@utl/shared-node";

import type { TokenCipher } from "../tokenCipher.js";
import type { RedisQrBus, QrControlFrame } from "../pubsub/qrBus.js";
import { createAuthStore } from "../auth/pgAuthStore.js";
import type { Logger } from "../logger.js";
import type { EventPublisher } from "../inbound/publisher.js";
import { normalizeBaileysMessage } from "../inbound/normalizer.js";

const OWNER_TTL_SECONDS = 30;
const HEARTBEAT_INTERVAL_MS = 10_000;
const RECONNECT_STATUS_CODE = DisconnectReason.restartRequired;

export interface SessionManagerDeps {
  pool: Pool;
  redis: Redis;
  cipher: TokenCipher;
  qrBus: RedisQrBus;
  podHostname: string;
  logger: Logger;
  inboundPublisher: EventPublisher;
}

interface ActiveSession {
  socket: WASocket;
  heartbeatTimer: ReturnType<typeof setInterval>;
  accountId: string;
  sessionId: string;
  companyId: string;
  wipe: () => Promise<void>;
}

function ownerKey(accountId: string): string {
  return `qr:owner:${accountId}`;
}

/**
 * Map Baileys' WebMessageInfoStatus enum values to our canonical StatusUpdate status.
 * Numeric values from proto.WebMessageInfo.Status: ERROR=0, PENDING=1, SERVER_ACK=2,
 * DELIVERY_ACK=3, READ=4, PLAYED=5.
 */
function mapBaileysStatus(
  status: number | null | undefined,
): StatusUpdate["status"] | undefined {
  switch (status) {
    case proto.WebMessageInfo.Status.PENDING:
    case proto.WebMessageInfo.Status.SERVER_ACK:
      return "sent";
    case proto.WebMessageInfo.Status.DELIVERY_ACK:
      return "delivered";
    case proto.WebMessageInfo.Status.READ:
    case proto.WebMessageInfo.Status.PLAYED:
      return "read";
    case proto.WebMessageInfo.Status.ERROR:
      return "failed";
    default:
      return undefined;
  }
}

export class SessionManager {
  private readonly sessions = new Map<string, ActiveSession>();

  constructor(private readonly deps: SessionManagerDeps) {}

  /** Return the live Baileys socket for an account, or undefined if not owned by this pod. */
  getSocket(accountId: string): WASocket | undefined {
    return this.sessions.get(accountId)?.socket;
  }

  /** Dispatch a control command received from qr:control. */
  async handleControl(cmd: QrControlFrame): Promise<void> {
    const { type, whatsapp_account_id, session_id, company_id } = cmd;
    switch (type) {
      case "start":
        if (!session_id || !company_id) {
          this.deps.logger.warn(
            { event: "session.control.invalid", cmd },
            "start command missing session_id or company_id",
          );
          return;
        }
        await this.start({ accountId: whatsapp_account_id, companyId: company_id, sessionId: session_id });
        break;
      case "stop":
        await this.stop(whatsapp_account_id);
        break;
      case "logout":
        await this.logout(whatsapp_account_id);
        break;
      default: {
        // Exhaustiveness guard — the type widening from the wire means we may
        // receive unknown command types in future protocol versions.
        const exhaustive: never = type;
        this.deps.logger.warn(
          { event: "session.control.unknown", type: exhaustive },
          "received unknown control type",
        );
      }
    }
  }

  /** Start a Baileys session for the given account, taking pod ownership first. */
  async start(args: {
    accountId: string;
    companyId: string;
    sessionId: string;
  }): Promise<void> {
    const { accountId, companyId, sessionId } = args;
    const { pool, redis, cipher, qrBus, podHostname, logger } = this.deps;

    if (this.sessions.has(accountId)) {
      logger.info(
        { event: "session.already_active", accountId },
        "session already active on this pod — ignoring start",
      );
      return;
    }

    // Acquire ownership. SET NX returns "OK" on success, null if key existed.
    const acquired = await redis.set(
      ownerKey(accountId),
      podHostname,
      "EX",
      OWNER_TTL_SECONDS,
      "NX",
    );
    if (acquired !== "OK") {
      const currentOwner = await redis.get(ownerKey(accountId));
      if (currentOwner && currentOwner !== podHostname) {
        logger.info(
          { event: "session.ownership_refused", accountId, currentOwner },
          "another pod owns this account — refusing start",
        );
        return;
      }
      // Key exists but owned by us (e.g. pod restart) — refresh TTL and continue.
      await redis.expire(ownerKey(accountId), OWNER_TTL_SECONDS);
    }

    // Mark session as connecting in Postgres.
    await pool.query(
      `UPDATE wa_qr_sessions
          SET status = 'pending'
        WHERE whatsapp_account_id = $1
          AND status IN ('pending','awaiting_scan','pairing')`,
      [accountId],
    );

    const authStore = await createAuthStore({ pool, cipher, accountId, companyId });

    const sock = makeWASocket({
      auth: authStore.state,
      browser: ["UTL", "Chrome", "1.0"],
      printQRInTerminal: false,
      logger: logger.child({ accountId }) as Parameters<typeof makeWASocket>[0]["logger"],
    });

    // Heartbeat refreshes the Redis owner key every 10 s.
    const heartbeatTimer = setInterval(() => {
      void redis.expire(ownerKey(accountId), OWNER_TTL_SECONDS);
    }, HEARTBEAT_INTERVAL_MS);

    const session: ActiveSession = {
      socket: sock,
      heartbeatTimer,
      accountId,
      sessionId,
      companyId,
      wipe: authStore.wipe,
    };
    this.sessions.set(accountId, session);

    // Save creds whenever Baileys signals they changed.
    sock.ev.on("creds.update", () => {
      void authStore.saveCreds();
    });

    sock.ev.on("connection.update", (update) => {
      void this.handleConnectionUpdate(session, update);
    });

    sock.ev.on("messages.upsert", ({ messages, type }) => {
      void (async () => {
        if (type !== "notify") return;
        for (const raw of messages) {
          const envelope = normalizeBaileysMessage(raw, {
            companyId,
            whatsappAccountId: accountId,
            eventId: randomUUID(),
          });
          if (envelope === null) continue;
          try {
            await this.deps.inboundPublisher.publishMessage(envelope, envelope.event_id);
          } catch (err) {
            logger.error(
              { err, event: "inbound.publish_failed", accountId, wamid: envelope.message.wamid },
              "inbound publish failed",
            );
          }
        }
      })();
    });

    sock.ev.on("messages.update", (updates) => {
      void (async () => {
        for (const update of updates) {
          const wamid = update.key?.id;
          if (!wamid) continue;

          // Baileys delivers receipts via update.update.status (WebMessageInfoStatus enum)
          // or update.update.userReceipt (array of MessageUserReceipt).
          const statusEnum = update.update?.status;
          const userReceipts = update.update?.userReceipt;

          let canonicalStatus: StatusUpdate["status"] | undefined;

          if (statusEnum !== undefined) {
            canonicalStatus = mapBaileysStatus(statusEnum);
          } else if (Array.isArray(userReceipts) && userReceipts.length > 0) {
            // Take the highest-ranked receipt across all recipients.
            const receipt = userReceipts[userReceipts.length - 1] as Record<string, unknown>;
            if (receipt["readTimestamp"] !== undefined) {
              canonicalStatus = "read";
            } else if (receipt["receiptTimestamp"] !== undefined) {
              canonicalStatus = "delivered";
            }
          }

          if (!canonicalStatus) continue;

          const statusUpdate: StatusUpdate = {
            schema_version: SCHEMA_VERSION,
            event_id: randomUUID(),
            company_id: companyId,
            whatsapp_account_id: accountId,
            wamid,
            status: canonicalStatus,
            timestamp: new Date().toISOString(),
            raw: update,
          };

          try {
            await this.deps.inboundPublisher.publishStatus(statusUpdate, statusUpdate.event_id);
          } catch (err) {
            logger.error(
              { err, event: "inbound.status.publish_failed", accountId, wamid },
              "status publish failed",
            );
          }
        }
      })();
    });

    logger.info(
      { event: "session.started", accountId, sessionId, podHostname },
      "baileys session started",
    );
  }

  /** Close the socket and release Redis ownership without wiping auth. */
  async stop(accountId: string): Promise<void> {
    const session = this.sessions.get(accountId);
    if (!session) return;

    await this.teardown(session, "disconnected", false);
  }

  /** Close the socket, wipe auth store, and mark session logged_out. */
  async logout(accountId: string): Promise<void> {
    const session = this.sessions.get(accountId);
    if (!session) return;

    await this.teardown(session, "logged_out", true);
    await this.deps.qrBus.publishEvent(session.sessionId, "closed", {
      reason: "logged_out",
    });
  }

  /** Close all active sessions (called on SIGTERM). */
  async stopAll(): Promise<void> {
    const accounts = [...this.sessions.keys()];
    await Promise.allSettled(accounts.map((id) => this.stop(id)));
  }

  private async teardown(
    session: ActiveSession,
    status: string,
    wipeAuth: boolean,
  ): Promise<void> {
    const { accountId, sessionId, companyId } = session;
    const { pool, redis, logger } = this.deps;

    clearInterval(session.heartbeatTimer);
    this.sessions.delete(accountId);

    try {
      session.socket.end(undefined);
    } catch {
      // Socket may already be closed.
    }

    if (wipeAuth) {
      await session.wipe();
    }

    await redis.del(ownerKey(accountId));

    await pool.query(
      `UPDATE wa_qr_sessions
          SET status   = $2,
              ended_at = now()
        WHERE whatsapp_account_id = $1
          AND status IN ('pending','awaiting_scan','pairing','connected')`,
      [accountId, status],
    );

    logger.info(
      { event: "session.torn_down", accountId, sessionId, companyId, status, wipeAuth },
      "session torn down",
    );
  }

  private async handleConnectionUpdate(
    session: ActiveSession,
    update: Partial<ConnectionState>,
  ): Promise<void> {
    const { pool, qrBus, logger } = this.deps;
    const { accountId, sessionId } = session;

    // QR code available — push to Redis for SSE relay.
    if (update.qr) {
      logger.info({ event: "session.qr_generated", accountId }, "QR code generated");
      await qrBus.publishEvent(sessionId, "qr", { data: update.qr });
      await pool.query(
        `UPDATE wa_qr_sessions
            SET status = 'awaiting_scan'
          WHERE whatsapp_account_id = $1
            AND status IN ('pending','awaiting_scan','pairing')`,
        [accountId],
      );
    }

    if (update.connection === "connecting") {
      await pool.query(
        `UPDATE wa_qr_sessions
            SET status = 'pairing'
          WHERE whatsapp_account_id = $1
            AND status = 'awaiting_scan'`,
        [accountId],
      );
    }

    if (update.connection === "open") {
      const user = session.socket.user;
      const displayPhone = user?.id ?? null;
      const displayName = user?.name ?? null;

      await pool.query(
        `UPDATE wa_qr_sessions
            SET status = 'connected'
          WHERE whatsapp_account_id = $1`,
        [accountId],
      );
      await pool.query(
        `UPDATE whatsapp_accounts
            SET qr_paired_at   = now(),
                display_phone  = $2,
                display_name   = $3
          WHERE id = $1`,
        [accountId, displayPhone, displayName],
      );

      await qrBus.publishEvent(sessionId, "paired", {
        displayPhone,
        displayName,
      });

      logger.info(
        { event: "session.paired", accountId, sessionId, displayPhone },
        "whatsapp account paired",
      );
    }

    if (update.connection === "close") {
      const statusCode =
        update.lastDisconnect?.error instanceof Boom
          ? update.lastDisconnect.error.output.statusCode
          : undefined;

      logger.info(
        { event: "session.close", accountId, sessionId, statusCode },
        "connection closed",
      );

      if (statusCode === DisconnectReason.loggedOut) {
        await this.teardown(session, "logged_out", true);
        await qrBus.publishEvent(sessionId, "closed", { reason: "logged_out" });
        return;
      }

      if (statusCode === RECONNECT_STATUS_CODE) {
        // Baileys signals the connection should restart (e.g. protocol version
        // negotiation required). Reconnect once by reusing the existing auth.
        logger.info(
          { event: "session.reconnect", accountId, reason: "restartRequired" },
          "auto-reconnecting",
        );
        this.sessions.delete(accountId);
        clearInterval(session.heartbeatTimer);
        // Re-enter start with same args — auth is already saved in Postgres.
        await this.start({ accountId, companyId: session.companyId, sessionId });
        return;
      }

      // Other disconnects: publish closed frame, clean up.
      const reason = statusCode != null ? String(statusCode) : "unknown";
      await this.teardown(session, "disconnected", false);
      await qrBus.publishEvent(sessionId, "closed", { reason });
    }
  }
}
