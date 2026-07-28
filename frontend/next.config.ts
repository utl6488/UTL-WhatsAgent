import type { NextConfig } from "next";
import path from "path";
import { withSentryConfig } from "@sentry/nextjs";

// Same-origin proxy to the backend. The browser hits `/api/v1/*` and Next.js
// rewrites it to `${BACKEND_INTERNAL_URL}/api/v1/*` — no CORS to configure,
// httpOnly cookies stay first-party. `BACKEND_INTERNAL_URL` is read at build
// time; override via `.env.local` when the backend isn't on localhost:8000.
const BACKEND_URL = process.env.BACKEND_INTERNAL_URL ?? "http://localhost:8000";

const nextConfig: NextConfig = {
  turbopack: {
    root: path.resolve(__dirname),
  },
  async rewrites() {
    return [
      {
        source: "/api/v1/:path*",
        destination: `${BACKEND_URL}/api/v1/:path*`,
      },
      // Socket.IO passthrough for the realtime channel. Harmless if the client
      // is SSE-only — SSE lives at /api/v1/conversations/{id}/stream and is
      // already covered by the rewrite above.
      {
        source: "/socket.io/:path*",
        destination: `${BACKEND_URL}/socket.io/:path*`,
      },
    ];
  },
};

// Only wrap with Sentry if the DSN is configured — keeps builds working without it
const hasSentryDsn = !!process.env.NEXT_PUBLIC_SENTRY_DSN;

export default hasSentryDsn
  ? withSentryConfig(nextConfig, {
      // Suppresses source map uploading logs during build
      silent: true,
      org: process.env.SENTRY_ORG,
      project: process.env.SENTRY_PROJECT,
    })
  : nextConfig;
