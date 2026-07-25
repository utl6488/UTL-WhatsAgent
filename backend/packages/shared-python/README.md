# utl-shared

Shared Python building blocks for the UTL-WhatsAgent backend services (`api`, `ai-worker`).

Member of the `backend/` uv workspace — installed editably into `backend/.venv` when you
run `uv sync --all-packages --all-groups` from the workspace root. No standalone
installation needed.

Subpackages: `config`, `db`, `models`, `schemas`, `messaging`, `cache`, `observability`,
`security`, `errors`. See `backend/PLAN.md` §2 for the full architecture.
