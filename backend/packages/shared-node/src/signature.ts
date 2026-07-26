// Meta Cloud API webhook signature verification.
//
// Meta signs the raw request body with HMAC-SHA256 using the app secret and puts the
// hex digest into `X-Hub-Signature-256: sha256=<hex>`. We must compare against the raw
// bytes (never a JSON round-trip) using a timing-safe equality check.

import { createHmac, timingSafeEqual } from "node:crypto";

/**
 * Return true if the header matches HMAC-SHA256(rawBody, appSecret).
 *
 * Malformed headers, missing prefix, and length mismatches all return false — never
 * throw, so upstream callers can reduce the branching down to a boolean.
 */
export function verifyMetaSignature({
  rawBody,
  header,
  appSecret,
}: {
  rawBody: Buffer | string;
  header: string | undefined | null;
  appSecret: string;
}): boolean {
  if (!header || !appSecret) return false;
  const prefix = "sha256=";
  if (!header.startsWith(prefix)) return false;

  const provided = header.slice(prefix.length).trim();
  const expected = createHmac("sha256", appSecret)
    .update(typeof rawBody === "string" ? Buffer.from(rawBody, "utf8") : rawBody)
    .digest("hex");

  if (provided.length !== expected.length) return false;

  const providedBuf = Buffer.from(provided, "utf8");
  const expectedBuf = Buffer.from(expected, "utf8");
  return timingSafeEqual(providedBuf, expectedBuf);
}
