// Prometheus metrics registry + Fastify plugin exposing `GET /metrics`.
//
// prom-client's default registry collects process + gc metrics automatically once
// `collectDefaultMetrics()` is called. Any app-defined counters/histograms should
// be created against `registry` (exported below) so they land on the same scrape.

import type { FastifyInstance } from "fastify";
import { collectDefaultMetrics, Registry } from "prom-client";

export const registry = new Registry();
let defaultsCollected = false;

export function ensureDefaultMetrics(): Registry {
  if (!defaultsCollected) {
    collectDefaultMetrics({ register: registry });
    defaultsCollected = true;
  }
  return registry;
}

export async function registerMetricsRoute(app: FastifyInstance): Promise<void> {
  ensureDefaultMetrics();
  app.get("/metrics", async (_req, reply) => {
    reply.header("Content-Type", registry.contentType);
    return registry.metrics();
  });
}
