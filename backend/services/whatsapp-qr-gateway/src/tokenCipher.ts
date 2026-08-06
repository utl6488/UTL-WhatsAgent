// Fernet-compatible cipher for auth blobs stored at rest.
//
// Mirrors `app/security/tokens.py::TokenCipher` on the Python side and extends
// the existing `whatsapp-gateway/src/tokenCipher.ts` with an `encrypt()` method.
//
// Wire format (same as Fernet):
//   0x80 | timestamp (8B big-endian) | IV (16B) | AES-128-CBC(pkcs7) | HMAC-SHA256(32B)
//   → base64url-encoded (no padding coercion needed at decode time, but we strip it).
//
// Key derivation: SHA-256(KEK) → 32 bytes; first 16 are the HMAC signing key,
// last 16 are the AES-128-CBC encryption key.

import {
  createCipheriv,
  createDecipheriv,
  createHash,
  createHmac,
  randomBytes,
  timingSafeEqual,
} from "node:crypto";

export class TokenCipherError extends Error {}

function toBase64Url(buf: Buffer): string {
  return buf.toString("base64").replace(/\+/g, "-").replace(/\//g, "_").replace(/=/g, "");
}

function fromBase64Url(input: string): Buffer {
  const padded = input.replace(/-/g, "+").replace(/_/g, "/");
  const pad = padded.length % 4;
  return Buffer.from(pad === 0 ? padded : padded + "=".repeat(4 - pad), "base64");
}

export class TokenCipher {
  private readonly signingKey: Buffer;
  private readonly encryptionKey: Buffer;

  constructor(kek: string) {
    if (!kek) throw new Error("TokenCipher requires a non-empty KEK");
    const derived = createHash("sha256").update(kek, "utf8").digest();
    this.signingKey = derived.subarray(0, 16);
    this.encryptionKey = derived.subarray(16, 32);
  }

  /** Encrypt plaintext to a Fernet-format base64url token. */
  encrypt(plaintext: string): string {
    const iv = randomBytes(16);
    const timestampSecs = Math.floor(Date.now() / 1000);

    const cipher = createCipheriv("aes-128-cbc", this.encryptionKey, iv);
    const ciphertext = Buffer.concat([cipher.update(plaintext, "utf8"), cipher.final()]);

    const version = Buffer.from([0x80]);
    const tsBuf = Buffer.alloc(8);
    tsBuf.writeBigUInt64BE(BigInt(timestampSecs));

    const signed = Buffer.concat([version, tsBuf, iv, ciphertext]);
    const hmac = createHmac("sha256", this.signingKey).update(signed).digest();

    return toBase64Url(Buffer.concat([signed, hmac]));
  }

  /** Decrypt a Fernet-format base64url token back to plaintext. */
  decrypt(ciphertext: string): string {
    const raw = fromBase64Url(ciphertext);
    if (raw.length < 1 + 8 + 16 + 32 || raw[0] !== 0x80) {
      throw new TokenCipherError("token payload is not a valid Fernet blob");
    }
    const hmacOffset = raw.length - 32;
    const signed = raw.subarray(0, hmacOffset);
    const signature = raw.subarray(hmacOffset);

    const expected = createHmac("sha256", this.signingKey).update(signed).digest();
    if (!timingSafeEqual(expected, signature)) {
      throw new TokenCipherError("token HMAC mismatch");
    }

    const iv = raw.subarray(1 + 8, 1 + 8 + 16);
    const body = raw.subarray(1 + 8 + 16, hmacOffset);
    const decipher = createDecipheriv("aes-128-cbc", this.encryptionKey, iv);
    try {
      const plaintext = Buffer.concat([decipher.update(body), decipher.final()]);
      return plaintext.toString("utf8");
    } catch (err) {
      throw new TokenCipherError(
        `token decryption failed: ${(err as Error).message ?? "unknown"}`,
      );
    }
  }
}
