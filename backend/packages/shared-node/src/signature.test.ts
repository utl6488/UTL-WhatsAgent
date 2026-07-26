import { createHmac } from "node:crypto";

import { describe, expect, it } from "vitest";

import { verifyMetaSignature } from "./signature.js";

const secret = "meta-app-secret-value";

function sign(body: string): string {
  return "sha256=" + createHmac("sha256", secret).update(body).digest("hex");
}

describe("verifyMetaSignature", () => {
  it("accepts a matching signature", () => {
    const body = '{"hello":"world"}';
    expect(verifyMetaSignature({ rawBody: body, header: sign(body), appSecret: secret })).toBe(
      true,
    );
  });

  it("rejects a mismatched signature", () => {
    expect(
      verifyMetaSignature({
        rawBody: "{}",
        header: sign("different"),
        appSecret: secret,
      }),
    ).toBe(false);
  });

  it("rejects missing prefix", () => {
    const body = "{}";
    const hex = createHmac("sha256", secret).update(body).digest("hex");
    expect(
      verifyMetaSignature({ rawBody: body, header: hex, appSecret: secret }),
    ).toBe(false);
  });

  it("rejects missing header", () => {
    expect(
      verifyMetaSignature({ rawBody: "{}", header: undefined, appSecret: secret }),
    ).toBe(false);
  });

  it("rejects when secret is empty", () => {
    expect(
      verifyMetaSignature({ rawBody: "{}", header: sign("{}"), appSecret: "" }),
    ).toBe(false);
  });
});
