// OpenTelemetry SDK bootstrap for the whatsapp-gateway.
//
// Must be imported BEFORE any instrumented libraries (fastify, amqplib, http).
// The recommended pattern is `node --require ./dist/telemetry/otel.js dist/main.js`
// but we bootstrap from `main.ts` at the top of the file so `npm run dev` (tsx)
// works too.
//
// Auto-instrumentations attached via `getNodeAutoInstrumentations` cover fastify,
// http, amqplib, pg, and net — everything we currently use. Each is opt-out via
// env var if it becomes noisy.
//
// This module is a no-op when `ENABLE_OTEL` is falsy (env-flag guard).

import { getNodeAutoInstrumentations } from "@opentelemetry/auto-instrumentations-node";
import { OTLPTraceExporter } from "@opentelemetry/exporter-trace-otlp-http";
import { Resource } from "@opentelemetry/resources";
import { NodeSDK } from "@opentelemetry/sdk-node";
import {
  ATTR_SERVICE_NAME,
  ATTR_SERVICE_VERSION,
} from "@opentelemetry/semantic-conventions";

interface OtelBootstrapOpts {
  serviceName: string;
  serviceVersion?: string;
  otlpEndpoint?: string;
  environment?: string;
  enabled?: boolean;
}

let sdk: NodeSDK | null = null;

export function startOtel(opts: OtelBootstrapOpts): void {
  if (!opts.enabled) {
    return;
  }
  if (sdk !== null) {
    return;
  }

  const endpoint = opts.otlpEndpoint
    ? `${opts.otlpEndpoint.replace(/\/$/, "")}/v1/traces`
    : undefined;

  sdk = new NodeSDK({
    resource: new Resource({
      [ATTR_SERVICE_NAME]: opts.serviceName,
      [ATTR_SERVICE_VERSION]: opts.serviceVersion ?? "0.1.0",
      "deployment.environment": opts.environment ?? "local",
    }),
    traceExporter: new OTLPTraceExporter(endpoint ? { url: endpoint } : {}),
    instrumentations: [
      getNodeAutoInstrumentations({
        // Fastify + http + amqplib cover our critical path. Filesystem is chatty
        // and adds no useful signal to production traces.
        "@opentelemetry/instrumentation-fs": { enabled: false },
      }),
    ],
  });

  sdk.start();
  process.on("SIGTERM", () => {
    void shutdownOtel();
  });
}

export async function shutdownOtel(): Promise<void> {
  if (sdk === null) {
    return;
  }
  try {
    await sdk.shutdown();
  } finally {
    sdk = null;
  }
}

export function isOtelStarted(): boolean {
  return sdk !== null;
}
