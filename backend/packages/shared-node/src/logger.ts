// Structured JSON logger for Node services.
//
// Wraps `pino` with a single consistent field set matching the Python side
// (see `utl_shared/observability/logging.py`). Keep the payload contract
// tight: timestamp, level, service, event/message, correlation_id, tenant_id.

import pino, { type Logger, type LoggerOptions } from "pino";

export interface LogContext {
  correlationId?: string;
  tenantId?: string;
  userId?: string;
  traceId?: string;
  spanId?: string;
}

export interface BuildLoggerOptions {
  service: string;
  level?: string;
  pretty?: boolean;
}

/**
 * Build a service-scoped logger.
 *
 * `pretty` is off by default (JSON in production). Set it via env for local dev
 * (`LOG_PRETTY=1`) so console output stays readable.
 */
export function buildLogger(opts: BuildLoggerOptions): Logger {
  const options: LoggerOptions = {
    level: opts.level ?? "info",
    base: { service: opts.service },
    timestamp: pino.stdTimeFunctions.isoTime,
    formatters: {
      level: (label) => ({ level: label }),
    },
    redact: {
      paths: ["req.headers.authorization", "*.access_token", "*.password"],
      remove: true,
    },
  };

  if (opts.pretty) {
    return pino({
      ...options,
      transport: { target: "pino-pretty", options: { singleLine: true } },
    });
  }
  return pino(options);
}

export function withContext(logger: Logger, ctx: LogContext): Logger {
  const bindings: Record<string, unknown> = {};
  if (ctx.correlationId) bindings.correlation_id = ctx.correlationId;
  if (ctx.tenantId) bindings.tenant_id = ctx.tenantId;
  if (ctx.userId) bindings.user_id = ctx.userId;
  if (ctx.traceId) bindings.trace_id = ctx.traceId;
  if (ctx.spanId) bindings.span_id = ctx.spanId;
  return logger.child(bindings);
}
