// Fernet-compatible decryption for WhatsApp access tokens stored at rest.
//
// Mirrors `app/security/tokens.py::TokenCipher`. The KEK is hashed with SHA-256 to
// produce a 32-byte key; the first 16 bytes are the HMAC-SHA256 signing key, the
// second 16 bytes are the AES-128-CBC encryption key. Token format is:
//
//   0x80 | timestamp (8B big-endian) | IV (16B) | ciphertext | HMAC (32B)
//
// all concatenated then base64url-encoded.

import { createDecipheriv, createHash, createHmac, timingSafeEqual } from "node:crypto";

export class TokenCipherError extends Error {}

function fromBase64Url(input: string): Buffer {
  // Fernet tokens are URL-safe base64 without padding coercion; Node's Buffer accepts
  // both when we replace the characters and re-pad.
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
