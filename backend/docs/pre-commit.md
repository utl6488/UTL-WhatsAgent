# Pre-commit hooks

We run pre-commit hooks locally so leaks + style regressions never leave your
laptop. Same hooks re-run in CI as the second line of defence.

## Install (one-time, per machine)

```bash
pip install pre-commit
cd /path/to/repo/root
pre-commit install
```

`pre-commit install` installs a git hook at `.git/hooks/pre-commit` that fires on
every `git commit`. To run the full suite manually against everything (not just
your staged files):

```bash
pre-commit run --all-files
```

## What runs

Fast, targeted checks — the whole set should finish in under 5 seconds on a
typical diff:

- **trailing whitespace / EOF newlines / mixed line endings** — style hygiene.
- **check-yaml** — parses `backend/infra/**/*.yml` and `.github/**/*.yml`.
- **check-added-large-files** — refuses > 500 KB blobs (bump the arg in
  `.pre-commit-config.yaml` if you have a legitimate need).
- **check-merge-conflict** — catches unresolved `<<<<<<<` markers.
- **detect-private-key** — refuses PEM-encoded private keys.
- **ruff (auto-fix + format)** — Python lint + formatting.
- **gitleaks** — secret-scanning. Blocks AWS/GCP/Stripe/OpenAI/Anthropic/Meta
  keys, high-entropy tokens, and generic patterns.

## Bypassing (don't)

If gitleaks flags a false positive:

- Preferred: add the specific finding to `.gitleaksignore` with a one-line reason.
- Nuclear: `git commit --no-verify`. Only use when you have to unblock a WIP
  branch and know you'll rebase-clean before the PR. **Never** use it on `main`.

## What's *not* here

- `mypy --strict` — too slow for pre-commit. CI runs it.
- `npm audit` / `pip-audit` — CI-only; they need network + a full sync.
- `pytest` — CI-only; the whole suite is fast (~40s) but pre-commit stays
  <5s deliberately.
