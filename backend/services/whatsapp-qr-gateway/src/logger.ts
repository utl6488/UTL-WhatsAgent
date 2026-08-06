// Structured logger with strict redaction. NEVER logs message text, auth blobs,
// or credentials. The redact list intentionally errs on the side of safety.

import pino, { type Logger } from "pino";

import type { QrGatewayEnv } from "./config.js";

// Redact paths that could contain PII or auth secrets.
// Pino's redact uses fast-redact syntax; wildcards only work one level deep,
// so we list both top-level and nested variants explicitly.
const REDACT_PATHS: string[] = [
  "*.text",
  "*.creds",
  "*.value_encrypted",
  "*.creds_encrypted",
  "*.body",
  "*.payload.body",
  "req.headers.authorization",
  // Also guard common direct-field names in case logged without a wrapper key.
  "text",
  "creds",
  "value_encrypted",
  "creds_encrypted",
  "body",
];

export function createLogger(env: Pick<QrGatewayEnv, "LOG_LEVEL" | "SERVICE_NAME">): Logger {
  return pino({
    level: env.LOG_LEVEL,
    base: { service: env.SERVICE_NAME },
    redact: {
      paths: REDACT_PATHS,
      censor: "[REDACTED]",
    },
  });
}

export type { Logger };
