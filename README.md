# UTL-WhatsAgent

A multi-tenant, AI-first WhatsApp customer support platform. Businesses connect a
WhatsApp number, upload a knowledge base, and configure an AI persona. The platform
then replies to customers on WhatsApp with answers grounded in that knowledge base,
and hands conversations to human agents when the AI isn't confident.

## Features

- **WhatsApp channels.** Connect through the official Meta Cloud API (webhooks) or
  through QR pairing (WhatsApp Web multi-device via Baileys).
- **RAG-grounded AI replies.** A LangGraph pipeline detects language, retrieves from
  Qdrant, calls the LLM (via LiteLLM: OpenAI, Anthropic, and others), scores
  confidence, then auto-replies or escalates.
- **Knowledge base.** Upload documents or crawl URLs (with SSRF protection). Content is
  extracted, chunked and embedded per tenant.
- **Human handoff.** A real-time agent inbox (SSE / Socket.IO), agent presence,
  auto-assignment, and the ability to take over a conversation.
- **Cost controls.** A semantic cache, short- and long-term conversation memory,
  per-tenant LLM budget guards, plan caps, and usage alerts.
- **SaaS foundations.** JWT auth with refresh tokens, invites, password reset, RBAC
  with custom roles, audit logging, billing and invoices, analytics rollups, and
  notifications.
- **Admin console.** Tenant management, system monitoring, and the audit log.
- **Observability.** OpenTelemetry traces (Jaeger), Prometheus metrics and SLO rules,
  Grafana dashboards, Sentry, and runbooks.

## Architecture

```
WhatsApp users
     │
     ├── Meta Cloud API ──► whatsapp-gateway (Node/Fastify)  ─┐
     │                                                       │  whatsapp.inbound
     └── QR / WA Web ─────► whatsapp-qr-gateway (Node/Baileys)┤  (RabbitMQ)
                                                             ▼
                                              ai-worker (Python/LangGraph)
                                     retrieval (Qdrant) · LLM (LiteLLM) · cache (Redis)
                                                             │  whatsapp.outbound
                                                             ▼
                                                gateways send the reply

frontend (Next.js) ──► api (FastAPI) ──► PostgreSQL · Redis · RabbitMQ · MinIO · Qdrant
```

The gateways only verify, normalize and enqueue messages, so slow LLM calls never put
webhook acknowledgement at risk. The AI worker is channel-agnostic. The API serves the
dashboard and pushes realtime events through Redis pub/sub.

## Repository layout

```
.
├── backend/                 # uv (Python) + npm (Node) monorepo
│   ├── services/
│   │   ├── api/                   # FastAPI: auth, tenants, KB, conversations, billing…
│   │   ├── ai-worker/             # LangGraph consumer: RAG, LLM routing, handoff
│   │   ├── whatsapp-gateway/      # Meta Cloud API webhook gateway (Fastify)
│   │   └── whatsapp-qr-gateway/   # QR-pairing gateway (Baileys)
│   ├── packages/
│   │   ├── shared-python/         # utl_shared: models, db, config, messaging, RAG, otel
│   │   └── shared-node/           # shared TS config, logger, schemas, signatures
│   ├── migrations/                # Alembic migrations
│   ├── infra/                     # docker-compose, Dockerfiles, Prometheus, Grafana, OTel, ZAP
│   ├── docs/                      # runbooks, QR-login docs, ship checklist
│   └── tests/load/                # k6 load tests
├── frontend/                # Next.js 16 / React 19 dashboard (pnpm)
│   ├── app/                       # routes: (auth), (dashboard), (admin), api/ proxies
│   └── features/                  # feature modules (conversations, knowledge-base, ai-config…)
├── .github/workflows/       # backend CI, security scans, ZAP baseline
├── dev.sh / stop.sh         # one-command local dev start / stop
├── PLAN.md                  # master architecture blueprint
└── INTEGRATION-TASKS.md     # frontend ↔ backend integration tracker
```

## Prerequisites

- Docker with Compose v2
- [uv](https://docs.astral.sh/uv/) ≥ 0.8 (it downloads Python 3.12 if needed)
- Node 20+, npm, and pnpm 9+
- GNU make

## Quick start

```bash
# 1. Configure the backend
cp backend/.env.example backend/.env     # add OPENAI_API_KEY / ANTHROPIC_API_KEY, etc.

# 2. Install dependencies
(cd backend && make install && npm install --workspaces)
(cd frontend && pnpm install)

# 3. Start everything
./dev.sh
```

`dev.sh` does the following:

1. Starts the Docker infrastructure.
2. Applies the Alembic migrations.
3. Runs the API, the AI worker, both gateways and the frontend natively with
   hot-reload.

Logs go to `.dev-logs/`. Press Ctrl+C to stop the app processes. Run `./stop.sh` to
stop the containers too, or `./stop.sh --reset` to also delete their data volumes.

You can skip parts of the stack with these flags:

| Flag | Effect |
|---|---|
| `--no-infra` | Assume Docker infrastructure is already running |
| `--no-worker` | Skip the AI worker |
| `--no-cloud` | Skip the Meta Cloud API gateway. It is skipped automatically when `META_APP_SECRET` is unset. |
| `--no-qr` | Skip the QR gateway |

### Create the first tenant

There is no built-in seed data, so register a company once:

```bash
curl -X POST http://localhost:8000/api/v1/auth/register \
  -H 'Content-Type: application/json' \
  -d '{"company_name":"Acme","company_slug":"acme","owner_email":"you@acme.example",
       "owner_password":"correct-horse-battery","owner_full_name":"You"}'
```

Then log in at http://localhost:3000/login.

### Local URLs

| Service | URL |
|---|---|
| Frontend | http://localhost:3000 |
| API / OpenAPI docs | http://localhost:8000 · http://localhost:8000/docs |
| RabbitMQ | http://localhost:15672 (guest/guest) |
| MinIO | http://localhost:9001 (minioadmin/minioadmin) |
| Mailhog | http://localhost:8025 |
| Jaeger | http://localhost:16686 |
| Prometheus | http://localhost:9090 |
| Grafana | http://localhost:3001 (admin/admin) |

## Development

Run these from `backend/` (`make help` lists every target):

```bash
make test              # pytest (api, ai-worker, shared) + vitest (Node)
make lint              # ruff + black --check + eslint
make typecheck         # mypy --strict + tsc
make migrate m="msg"   # create a new Alembic revision
make migrate-up        # apply pending migrations
make psql              # open psql against the dev database
```

Run these from `frontend/`:

```bash
pnpm typecheck
pnpm lint
pnpm build
pnpm test:e2e          # Playwright; needs the full stack running
pnpm gen:api           # regenerate the API client from the backend's OpenAPI spec
```

Pre-commit hooks are configured in `.pre-commit-config.yaml`. See
`backend/docs/pre-commit.md`.

## Configuration

- **Backend:** `backend/.env.example` documents every variable, including the database,
  Redis, RabbitMQ, Qdrant, object store, JWT, Meta, LLM keys and embeddings.
- **Frontend:** `frontend/.env.example` documents the API URL, the internal backend URL,
  and optional Sentry, PostHog and Stripe settings.

> **QR channel warning:** QR pairing uses the unofficial WhatsApp Web protocol and
> carries a risk of the number being banned. Only enable it with
> `ENABLE_QR_CHANNEL=true` once the operator has accepted the ToS warning. See
> `backend/docs/whatsapp-qr-login.md`.

## Further reading

- [`PLAN.md`](./PLAN.md): architecture, requirements and design decisions
- [`backend/README.md`](./backend/README.md): backend workspace details
- [`frontend/README.md`](./frontend/README.md): frontend wiring and conventions
- Service READMEs under `backend/services/*/README.md`
- Runbooks in [`backend/docs/runbooks/`](./backend/docs/runbooks/): SLOs, DLQ growth,
  AI worker latency, security incidents
