# UTL-WhatsAgent — frontend

Next.js 16 dashboard for the UTL-WhatsAgent platform. Pairs with the FastAPI
backend in `backend/`.

## Prerequisites

- Node 20+ and pnpm 9+.
- The backend running locally (see below) — the frontend proxies `/api/v1/*` to
  it, so a dead backend = a dead dashboard.

## Quickstart — full stack in one terminal each

### 1. Backend

```bash
cd backend
make dev            # brings up postgres/redis/rabbitmq/qdrant/otel-collector
                    # via docker compose. First run pulls images (~2 min).
make migrate-up     # applies Alembic migrations to the fresh Postgres
```

Once `docker compose ps` shows every service `healthy`, the API is on
`http://localhost:8000` (`GET /healthz` returns `{"status":"ok"}`).

### 2. Frontend

```bash
cd frontend
pnpm install
pnpm dev            # → http://localhost:3000
```

That's it. No env editing required — `frontend/.env.local` is already checked in
with `NEXT_PUBLIC_API_URL=http://localhost:8000` and every URL points where you
expect. See `.env.example` for what each variable does.

### 3. First tenant

The dashboard needs at least one company + one owner user. There's no seed
built-in — hit the register endpoint once:

```bash
curl -X POST http://localhost:8000/api/v1/auth/register \
  -H 'Content-Type: application/json' \
  -d '{
    "company_name": "Acme",
    "company_slug": "acme",
    "owner_email": "you@acme.example",
    "owner_password": "correct-horse-battery",
    "owner_full_name": "You"
  }'
```

Then log in at `http://localhost:3000/login` with those creds.

## How the wiring works

Browser → Next.js (same-origin, port 3000) → backend (port 8000):

- Auth flow: browser POSTs to `/api/auth/login` (a Next.js **route handler**
  under `app/api/auth/`) which proxies to the backend, then sets httpOnly
  cookies with the access + refresh tokens.
- All other calls: `apiFetch("/api/v1/foo")` in the browser hits same-origin
  `/api/v1/foo`, which Next.js `rewrites()` (see `next.config.ts`) forwards to
  `${BACKEND_INTERNAL_URL}/api/v1/foo`. Cookies ride along automatically.
- Realtime: SSE + Socket.IO both go through the same rewrite; no CORS setup.

## Common tasks

```bash
pnpm typecheck         # tsc --noEmit
pnpm lint              # eslint
pnpm build             # next build
pnpm test:e2e          # Playwright (needs backend + frontend up)
pnpm gen:api           # regenerate the API client from the backend's OpenAPI
```

## Env vars

Every var + default lives in `.env.example`. Nothing is required for local
dev — sensible defaults in `lib/utils/env.ts` cover the localhost case. Set
things explicitly when:

- You're running the backend on a non-default host / port.
- You want Sentry / PostHog / Stripe on (all optional).
- You're deploying — override every `NEXT_PUBLIC_*` and `BACKEND_INTERNAL_URL`.

## Editing conventions

The `frontend/AGENTS.md` note is real: this is Next.js 16 with breaking changes
from earlier majors. When in doubt, `node_modules/next/dist/docs/` has the
bundled reference — check there before writing routing / config / caching code
from memory.
