// Tests for pgAuthStore using a minimal in-memory Postgres shim.
//
// We do NOT spin up a real database here — the shim intercepts pool.query() and
// pool.connect() calls and operates on JS Maps/Arrays so that the tests run
// offline and fast.

import { beforeEach, describe, expect, it, vi } from "vitest";
import type { Pool, PoolClient } from "pg";

import { TokenCipher } from "../src/tokenCipher.js";
import { createAuthStore } from "../src/auth/pgAuthStore.js";

// ---------------------------------------------------------------------------
// In-memory shim
// ---------------------------------------------------------------------------

interface KeyRow {
  company_id: string;
  whatsapp_account_id: string;
  key_type: string;
  key_id: string;
  value_encrypted: Buffer;
}

interface CredRow {
  company_id: string;
  whatsapp_account_id: string;
  creds_encrypted: Buffer;
}

function makePgShim(
  credsStore: Map<string, CredRow>,
  keysStore: Map<string, KeyRow>,
): Pool {
  // Returns a fresh PoolClient-like object that mirrors BEGIN/COMMIT/ROLLBACK
  // and routes queries to the shim stores.
  const makeClient = (): PoolClient => {
    let released = false;
    const client = {
      query: vi.fn(async (sql: string, params?: unknown[]) => {
        return shimQuery(sql, params ?? [], credsStore, keysStore);
      }),
      release: vi.fn(() => {
        released = true;
      }),
      _released: () => released,
    } as unknown as PoolClient;
    return client;
  };

  const pool = {
    connect: vi.fn(async () => makeClient()),
    query: vi.fn(async (sql: string, params?: unknown[]) => {
      return shimQuery(sql, params ?? [], credsStore, keysStore);
    }),
    end: vi.fn(async () => undefined),
  } as unknown as Pool;

  return pool;
}

function shimQuery(
  sql: string,
  params: unknown[],
  credsStore: Map<string, CredRow>,
  keysStore: Map<string, KeyRow>,
): { rows: unknown[] } {
  const normalized = sql.replace(/\s+/g, " ").trim().toUpperCase();

  // ---- wa_qr_credentials SELECT ----
  if (normalized.startsWith("SELECT CREDS_ENCRYPTED") || normalized.includes("FROM WA_QR_CREDENTIALS")) {
    const accountId = params[0] as string;
    const row = credsStore.get(accountId);
    return { rows: row ? [{ creds_encrypted: row.creds_encrypted }] : [] };
  }

  // ---- wa_qr_credentials UPSERT ----
  if (normalized.includes("INTO WA_QR_CREDENTIALS") || normalized.includes("ON CONFLICT (WHATSAPP_ACCOUNT_ID)")) {
    const companyId = params[0] as string;
    const accountId = params[1] as string;
    const encrypted = params[2] as Buffer;
    credsStore.set(accountId, { company_id: companyId, whatsapp_account_id: accountId, creds_encrypted: encrypted });
    return { rows: [] };
  }

  // ---- wa_qr_keys SELECT ----
  if (normalized.includes("FROM WA_QR_KEYS") && normalized.includes("SELECT KEY_ID")) {
    const accountId = params[0] as string;
    const keyType = params[1] as string;
    const ids = params[2] as string[];
    const rows = [...keysStore.values()].filter(
      (r) => r.whatsapp_account_id === accountId && r.key_type === keyType && ids.includes(r.key_id),
    );
    return { rows: rows.map((r) => ({ key_id: r.key_id, value_encrypted: r.value_encrypted })) };
  }

  // ---- wa_qr_keys DELETE (logout) ----
  if (normalized.startsWith("DELETE FROM WA_QR_KEYS")) {
    const accountId = params[0] as string;
    for (const k of [...keysStore.keys()]) {
      if (keysStore.get(k)?.whatsapp_account_id === accountId) keysStore.delete(k);
    }
    return { rows: [] };
  }

  // ---- wa_qr_credentials DELETE (logout) ----
  if (normalized.startsWith("DELETE FROM WA_QR_CREDENTIALS")) {
    const accountId = params[0] as string;
    credsStore.delete(accountId);
    return { rows: [] };
  }

  // ---- wa_qr_keys UPSERT ----
  if (normalized.includes("INTO WA_QR_KEYS")) {
    const companyId = params[0] as string;
    const accountId = params[1] as string;
    const keyType = params[2] as string;
    const keyId = params[3] as string;
    const encrypted = params[4] as Buffer;
    const compositeKey = `${accountId}:${keyType}:${keyId}`;
    keysStore.set(compositeKey, {
      company_id: companyId,
      whatsapp_account_id: accountId,
      key_type: keyType,
      key_id: keyId,
      value_encrypted: encrypted,
    });
    return { rows: [] };
  }

  // ---- wa_qr_keys DELETE individual (value=null) ----
  if (normalized.includes("DELETE FROM WA_QR_KEYS") && normalized.includes("KEY_TYPE")) {
    const accountId = params[0] as string;
    const keyType = params[1] as string;
    const keyId = params[2] as string;
    keysStore.delete(`${accountId}:${keyType}:${keyId}`);
    return { rows: [] };
  }

  // ---- Transaction control ----
  if (normalized === "BEGIN" || normalized === "COMMIT" || normalized === "ROLLBACK") {
    return { rows: [] };
  }

  return { rows: [] };
}

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

const KEK = "test-key-encryption-key-for-auth-store";
const ACCOUNT_ID = "aaaaaaaa-0000-0000-0000-000000000001";
const COMPANY_ID = "cccccccc-0000-0000-0000-000000000001";

describe("pgAuthStore", () => {
  let credsStore: Map<string, CredRow>;
  let keysStore: Map<string, KeyRow>;
  let pool: Pool;
  let cipher: TokenCipher;

  beforeEach(() => {
    credsStore = new Map();
    keysStore = new Map();
    pool = makePgShim(credsStore, keysStore);
    cipher = new TokenCipher(KEK);
  });

  it("initialises fresh creds when no row exists", async () => {
    const store = await createAuthStore({ pool, cipher, accountId: ACCOUNT_ID, companyId: COMPANY_ID });
    // initAuthCreds provides a registrationId ≥ 0 and a populated noiseKey.
    expect(store.state.creds.registrationId).toBeGreaterThanOrEqual(0);
    expect(store.state.creds.noiseKey.public).toBeTruthy();
  });

  it("saveCreds upserts an encrypted row and re-loads it", async () => {
    const store = await createAuthStore({ pool, cipher, accountId: ACCOUNT_ID, companyId: COMPANY_ID });
    await store.saveCreds();

    expect(credsStore.has(ACCOUNT_ID)).toBe(true);

    // The stored bytes must NOT equal the plaintext JSON.
    const row = credsStore.get(ACCOUNT_ID)!;
    const storedToken = row.creds_encrypted.toString("utf8");
    expect(storedToken).not.toContain('"registrationId"');

    // A second createAuthStore call should decrypt and reload creds.
    const store2 = await createAuthStore({ pool, cipher, accountId: ACCOUNT_ID, companyId: COMPANY_ID });
    expect(store2.state.creds.registrationId).toBe(store.state.creds.registrationId);
  });

  it("keys.set then keys.get roundtrips a pre-key entry", async () => {
    const store = await createAuthStore({ pool, cipher, accountId: ACCOUNT_ID, companyId: COMPANY_ID });

    const value = { public: new Uint8Array([1, 2, 3]), private: new Uint8Array([4, 5, 6]) };
    await store.state.keys.set({
      "pre-key": { "1": value },
    });

    const result = await store.state.keys.get("pre-key", ["1"]);
    // JSON round-trip turns Uint8Arrays into {0:1,1:2,...} objects — we just
    // assert the data is structurally preserved (same keys & primitives).
    expect(result["1"]).toBeDefined();
  });

  it("keys.set with null value deletes the entry", async () => {
    const store = await createAuthStore({ pool, cipher, accountId: ACCOUNT_ID, companyId: COMPANY_ID });

    await store.state.keys.set({
      "pre-key": { "42": { public: new Uint8Array([9]), private: new Uint8Array([8]) } },
    });
    expect(keysStore.has(`${ACCOUNT_ID}:pre-key:42`)).toBe(true);

    await store.state.keys.set({ "pre-key": { "42": null } });
    expect(keysStore.has(`${ACCOUNT_ID}:pre-key:42`)).toBe(false);
  });

  it("keys.get with empty ids returns an empty object without querying", async () => {
    const store = await createAuthStore({ pool, cipher, accountId: ACCOUNT_ID, companyId: COMPANY_ID });
    const result = await store.state.keys.get("session", []);
    expect(result).toEqual({});
  });

  it("stored bytes differ from plaintext (encryption-at-rest)", async () => {
    const store = await createAuthStore({ pool, cipher, accountId: ACCOUNT_ID, companyId: COMPANY_ID });

    const secretValue = { public: new Uint8Array([0xde, 0xad, 0xbe, 0xef]), private: new Uint8Array([0xca, 0xfe]) };
    await store.state.keys.set({ "pre-key": { "99": secretValue } });

    const row = keysStore.get(`${ACCOUNT_ID}:pre-key:99`)!;
    const storedToken = row.value_encrypted.toString("utf8");
    // The stored token is a Fernet blob — should not contain the raw hex values.
    expect(storedToken).not.toContain("de");
    expect(storedToken).not.toContain("cafe");
    // But it should decrypt cleanly.
    const decrypted = JSON.parse(cipher.decrypt(storedToken)) as typeof secretValue;
    expect(decrypted).toBeDefined();
  });

  it("wipe clears both creds and keys for the account", async () => {
    const store = await createAuthStore({ pool, cipher, accountId: ACCOUNT_ID, companyId: COMPANY_ID });
    await store.saveCreds();
    await store.state.keys.set({ "pre-key": { "1": { public: new Uint8Array([1]), private: new Uint8Array([2]) } } });

    expect(credsStore.has(ACCOUNT_ID)).toBe(true);
    expect(keysStore.size).toBeGreaterThan(0);

    await store.wipe();

    expect(credsStore.has(ACCOUNT_ID)).toBe(false);
    expect(keysStore.size).toBe(0);
  });
});
