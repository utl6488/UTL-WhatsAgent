import { z } from "zod";

const envSchema = z.object({
  // Public environment variables (available in browser).
  //
  // `NEXT_PUBLIC_API_URL` is the ROOT of the backend (no `/api/v1` suffix).
  // Callers add the versioned prefix in the fetch path — see `lib/api/client.ts`
  // + `app/api/**/route.ts` proxy handlers, both of which do `${URL}/api/v1/...`.
  // Locally the browser hits same-origin `/api/v1/*` and Next.js `rewrites()`
  // proxies those to this URL (see `next.config.ts`).
  NEXT_PUBLIC_APP_URL: z.string().url().optional().default("http://localhost:3000"),
  NEXT_PUBLIC_API_URL: z.string().url().optional().default("http://localhost:8000"),
  NEXT_PUBLIC_SOCKET_URL: z.string().url().optional().default("http://localhost:8000"),
  NEXT_PUBLIC_STRIPE_PUBLISHABLE_KEY: z.string().optional(),
  NEXT_PUBLIC_SENTRY_DSN: z.string().optional(),
  NEXT_PUBLIC_POSTHOG_KEY: z.string().optional(),
  NEXT_PUBLIC_ENV: z
    .enum(["development", "staging", "production"])
    .optional()
    .default("development"),

  // Server-only environment variables.
  //
  // `BACKEND_INTERNAL_URL` is what the Next.js server (route handlers +
  // rewrites) uses to reach the backend. In a compose stack it'd be
  // `http://api:8000`; on a laptop it matches `NEXT_PUBLIC_API_URL`.
  BACKEND_INTERNAL_URL: z.string().url().optional().default("http://localhost:8000"),
  SESSION_COOKIE_SECRET: z.string().optional(),
  NODE_ENV: z
    .enum(["development", "test", "production"])
    .optional()
    .default("development"),
});

export type Env = z.infer<typeof envSchema>;

function validateEnv(): Env {
  const parsed = envSchema.safeParse({
    NEXT_PUBLIC_APP_URL: process.env.NEXT_PUBLIC_APP_URL,
    NEXT_PUBLIC_API_URL: process.env.NEXT_PUBLIC_API_URL,
    NEXT_PUBLIC_SOCKET_URL: process.env.NEXT_PUBLIC_SOCKET_URL,
    NEXT_PUBLIC_STRIPE_PUBLISHABLE_KEY: process.env.NEXT_PUBLIC_STRIPE_PUBLISHABLE_KEY,
    NEXT_PUBLIC_SENTRY_DSN: process.env.NEXT_PUBLIC_SENTRY_DSN,
    NEXT_PUBLIC_POSTHOG_KEY: process.env.NEXT_PUBLIC_POSTHOG_KEY,
    NEXT_PUBLIC_ENV: process.env.NEXT_PUBLIC_ENV,
    BACKEND_INTERNAL_URL: process.env.BACKEND_INTERNAL_URL,
    SESSION_COOKIE_SECRET: process.env.SESSION_COOKIE_SECRET,
    NODE_ENV: process.env.NODE_ENV,
  });

  if (!parsed.success) {
    console.error("❌ Invalid environment variables:", parsed.error.format());
    throw new Error("Invalid environment variables. Check server logs for details.");
  }

  return parsed.data;
}

export const env = validateEnv();
