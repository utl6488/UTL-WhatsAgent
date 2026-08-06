// Postgres-backed Baileys AuthenticationState.
//
// Two tables (see migration 0016_whatsapp_qr_login):
//   wa_qr_credentials  — one row per account, holds the full AuthenticationCreds blob.
//   wa_qr_keys         — many rows per account; composite PK (account_id, key_type, key_id).
//
// All values are encrypted via TokenCipher before storage.  The bytea columns store
// UTF-8 bytes of the base64url token string produced by cipher.encrypt().

import type { Pool } from "pg";

import type { AuthenticationCreds, SignalDataSet, SignalDataTypeMap, SignalKeyStore } from "@whiskeysockets/baileys";
import { initAuthCreds } from "@whiskeysockets/baileys";

import type { TokenCipher } from "../tokenCipher.js";

export interface AuthStoreDeps {
  pool: Pool;
  cipher: TokenCipher;
  accountId: string;
  companyId: string;
}

export interface PgAuthStore {
  state: {
    creds: AuthenticationCreds;
    keys: SignalKeyStore;
  };
  saveCreds(): Promise<void>;
  wipe(): Promise<void>;
}

function encryptValue(cipher: TokenCipher, value: unknown): Buffer {
  const token = cipher.encrypt(JSON.stringify(value));
  return Buffer.from(token, "utf8");
}

function decryptValue<T>(cipher: TokenCipher, raw: Buffer | string): T {
  const token = typeof raw === "string" ? raw : raw.toString("utf8");
  return JSON.parse(cipher.decrypt(token)) as T;
}

export async function createAuthStore(deps: AuthStoreDeps): Promise<PgAuthStore> {
  const { pool, cipher, accountId, companyId } = deps;

  // --- Load or initialise credentials ---
  const credsRow = await pool.query<{ creds_encrypted: Buffer }>(
    `SELECT creds_encrypted
       FROM wa_qr_credentials
      WHERE whatsapp_account_id = $1`,
    [accountId],
  );

  let creds: AuthenticationCreds =
    credsRow.rows.length > 0
      ? decryptValue<AuthenticationCreds>(cipher, credsRow.rows[0]!.creds_encrypted)
      : initAuthCreds();

  // --- Keys store ---
  const keys: SignalKeyStore = {
    async get<T extends keyof SignalDataTypeMap>(
      type: T,
      ids: string[],
    ): Promise<{ [id: string]: SignalDataTypeMap[T] }> {
      if (ids.length === 0) return {};

      const { rows } = await pool.query<{ key_id: string; value_encrypted: Buffer }>(
        `SELECT key_id, value_encrypted
           FROM wa_qr_keys
          WHERE whatsapp_account_id = $1
            AND key_type = $2
            AND key_id = ANY($3::text[])`,
        [accountId, type, ids],
      );

      const result: { [id: string]: SignalDataTypeMap[T] } = {};
      for (const row of rows) {
        result[row.key_id] = decryptValue<SignalDataTypeMap[T]>(cipher, row.value_encrypted);
      }
      return result;
    },

    async set(data: SignalDataSet): Promise<void> {
      const client = await pool.connect();
      try {
        await client.query("BEGIN");

        for (const [rawType, entries] of Object.entries(data)) {
          const type = rawType as keyof SignalDataTypeMap;
          if (!entries) continue;

          for (const [id, value] of Object.entries(entries)) {
            if (value === null || value === undefined) {
              await client.query(
                `DELETE FROM wa_qr_keys
                  WHERE whatsapp_account_id = $1
                    AND key_type = $2
                    AND key_id = $3`,
                [accountId, type, id],
              );
            } else {
              const encrypted = encryptValue(cipher, value);
              await client.query(
                `INSERT INTO wa_qr_keys
                        (company_id, whatsapp_account_id, key_type, key_id, value_encrypted, updated_at)
                 VALUES ($1, $2, $3, $4, $5, now())
                 ON CONFLICT (whatsapp_account_id, key_type, key_id)
                 DO UPDATE SET value_encrypted = EXCLUDED.value_encrypted,
                               updated_at     = EXCLUDED.updated_at`,
                [companyId, accountId, type, id, encrypted],
              );
            }
          }
        }

        await client.query("COMMIT");
      } catch (err) {
        await client.query("ROLLBACK");
        throw err;
      } finally {
        client.release();
      }
    },
  };

  // --- Save creds ---
  async function saveCreds(): Promise<void> {
    const encrypted = encryptValue(cipher, creds);
    await pool.query(
      `INSERT INTO wa_qr_credentials
              (company_id, whatsapp_account_id, creds_encrypted, updated_at)
       VALUES ($1, $2, $3, now())
       ON CONFLICT (whatsapp_account_id)
       DO UPDATE SET creds_encrypted = EXCLUDED.creds_encrypted,
                     updated_at      = EXCLUDED.updated_at`,
      [companyId, accountId, encrypted],
    );
  }

  // --- Wipe: delete all rows for this account in one transaction ---
  async function wipe(): Promise<void> {
    const client = await pool.connect();
    try {
      await client.query("BEGIN");
      await client.query(
        `DELETE FROM wa_qr_keys WHERE whatsapp_account_id = $1`,
        [accountId],
      );
      await client.query(
        `DELETE FROM wa_qr_credentials WHERE whatsapp_account_id = $1`,
        [accountId],
      );
      await client.query("COMMIT");
    } catch (err) {
      await client.query("ROLLBACK");
      throw err;
    } finally {
      client.release();
    }
  }

  return {
    state: { creds, keys },
    saveCreds,
    wipe,
  };
}
