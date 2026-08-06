import { describe, expect, it } from "vitest";

import { TokenCipher, TokenCipherError } from "../src/tokenCipher.js";

const KEK = "dev-only-not-secure-please-rotate-in-prod";

describe("TokenCipher — roundtrip", () => {
  it("encrypts and decrypts a plain string", () => {
    const cipher = new TokenCipher(KEK);
    const plaintext = "hello-whatsapp-qr-gateway";
    expect(cipher.decrypt(cipher.encrypt(plaintext))).toBe(plaintext);
  });

  it("a token encrypted by one instance decrypts on a fresh instance with the same KEK", () => {
    const cipherA = new TokenCipher(KEK);
    const token = cipherA.encrypt("same-kek-round-trip");

    // Fresh instance — proves derive-key step is deterministic, not stored state.
    const cipherB = new TokenCipher(KEK);
    expect(cipherB.decrypt(token)).toBe("same-kek-round-trip");
  });

  it("produces distinct tokens on each encrypt call (random IV)", () => {
    const cipher = new TokenCipher(KEK);
    const t1 = cipher.encrypt("same plaintext");
    const t2 = cipher.encrypt("same plaintext");
    expect(t1).not.toBe(t2);
  });

  it("rejects a token produced with a different KEK", () => {
    const cipherA = new TokenCipher(KEK);
    const cipherB = new TokenCipher("totally-different-kek");
    const token = cipherA.encrypt("secret");
    expect(() => cipherB.decrypt(token)).toThrowError(TokenCipherError);
  });

  it("rejects a tampered token", () => {
    const cipher = new TokenCipher(KEK);
    const token = cipher.encrypt("secret");
    const mid = Math.floor(token.length / 2);
    const tampered =
      token.slice(0, mid) + (token[mid] === "A" ? "B" : "A") + token.slice(mid + 1);
    expect(() => cipher.decrypt(tampered)).toThrowError(TokenCipherError);
  });

  it("roundtrips a JSON payload (AuthenticationCreds-style object)", () => {
    const cipher = new TokenCipher(KEK);
    const payload = {
      registrationId: 42,
      noiseKey: { public: "abc", private: "def" },
      advSecretKey: "super-secret",
    };
    const token = cipher.encrypt(JSON.stringify(payload));
    const recovered = JSON.parse(cipher.decrypt(token)) as typeof payload;
    expect(recovered).toEqual(payload);
  });

  it("refuses an empty KEK", () => {
    expect(() => new TokenCipher("")).toThrow();
  });
});
