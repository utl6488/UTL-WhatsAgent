import { createHash, createHmac, randomBytes, createCipheriv } from "node:crypto";

import { describe, expect, it } from "vitest";

import { TokenCipher, TokenCipherError } from "./tokenCipher.js";

/**
 * Build a Fernet token compatible with `cryptography.fernet` — the format the Python
 * `TokenCipher` (services/api/app/security/tokens.py) emits when encrypting a WhatsApp
 * access token. The Node-side TokenCipher must round-trip against it byte-for-byte.
 */
function encryptForTest(kek: string, plaintext: string, timestamp: number): string {
  const derived = createHash("sha256").update(kek, "utf8").digest();
  const signingKey = derived.subarray(0, 16);
  const encryptionKey = derived.subarray(16, 32);
  const iv = randomBytes(16);

  const cipher = createCipheriv("aes-128-cbc", encryptionKey, iv);
  const ct = Buffer.concat([cipher.update(plaintext, "utf8"), cipher.final()]);

  const version = Buffer.from([0x80]);
  const tsBuf = Buffer.alloc(8);
  tsBuf.writeBigUInt64BE(BigInt(timestamp));
  const signed = Buffer.concat([version, tsBuf, iv, ct]);
  const hmac = createHmac("sha256", signingKey).update(signed).digest();

  return Buffer.concat([signed, hmac])
    .toString("base64")
    .replace(/\+/g, "-")
    .replace(/\//g, "_");
}

describe("TokenCipher", () => {
  const kek = "dev-only-not-secure-please-rotate-in-prod";

  it("decrypts a Fernet blob produced with the same KEK", () => {
    const token = encryptForTest(kek, "some-whatsapp-access-token", 1_721_770_000);
    const cipher = new TokenCipher(kek);
    expect(cipher.decrypt(token)).toBe("some-whatsapp-access-token");
  });

  it("rejects a tampered ciphertext with a TokenCipherError", () => {
    const token = encryptForTest(kek, "secret", 1_721_770_000);
    const cipher = new TokenCipher(kek);
    // Flip a middle character — HMAC must fail.
    const mid = Math.floor(token.length / 2);
    const tampered = token.slice(0, mid) + (token[mid] === "A" ? "B" : "A") + token.slice(mid + 1);
    expect(() => cipher.decrypt(tampered)).toThrowError(TokenCipherError);
  });

  it("rejects a token encrypted with a different KEK", () => {
    const token = encryptForTest("other-kek", "secret", 1_721_770_000);
    const cipher = new TokenCipher(kek);
    expect(() => cipher.decrypt(token)).toThrowError(TokenCipherError);
  });

  it("refuses an empty KEK at construction", () => {
    expect(() => new TokenCipher("")).toThrow();
  });
});
