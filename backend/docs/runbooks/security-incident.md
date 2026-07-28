# Security incident

Covers three categories: **secret leak**, **new CVE**, **suspected breach**.
Pick the section that matches; each is self-contained.

## Secret leak (API key / DB creds / token in git or logs)

**First 5 minutes — do these in parallel:**

1. **Rotate the specific secret.** Which credential is compromised determines
   where you rotate:
   - Anthropic / OpenAI keys → provider console, revoke old key, issue new one,
     update the secret in the deployment env var store, roll the relevant service.
   - Meta App Secret → Meta App console → Basic settings → Reset. Update
     `META_APP_SECRET` in the gateway env; verify signatures still succeed via
     `docker compose logs whatsapp-gateway | grep webhook.signature`.
   - Postgres / Redis / RabbitMQ creds → rotate in the managed service, update
     the service env, redeploy every consumer.
   - `JWT_SECRET` → this invalidates every active access token. Coordinate:
     rotate → deploy → users see 401 and re-log in. Do it during a low-traffic
     window if possible.
   - `TOKEN_ENCRYPTION_KEY` (the KEK for WhatsApp access tokens at rest) → this
     is more involved; see the "KEK rotation" playbook (TODO — file if we ever
     have to do it).
2. **Post in `#utl-security` naming the specific secret and the rotation status.**
   No details of the leak in that channel — just the fact.
3. **Take a git snapshot before purging** (only relevant if the leak is in git):
   ```
   git tag pre-purge-YYYYMMDD-HHMM HEAD
   git push --tags
   ```

**Then, once the credential is dead:**

4. **Purge from git history.** BFG is faster than filter-branch for this:
   ```
   bfg --replace-text patterns.txt   # patterns.txt: one leaked secret per line
   git reflog expire --expire=now --all && git gc --prune=now --aggressive
   git push --force-with-lease --all
   git push --force-with-lease --tags
   ```
   Warn every collaborator to re-clone; existing checkouts will keep the leak
   in their local reflog.
5. **Notify:** if the leak was in a public repo or logs sent to a third party,
   the legal + compliance team decides on customer notification. Do NOT decide
   this yourself.

**Post-mortem within 48 h.** Add whatever pattern the leak matched to the
`.gitleaksignore` reverse (i.e. tighten the rule) if gitleaks missed it.

## New CVE against a pinned dep

Triggered by: `security.yml` workflow failing on pip-audit / npm audit / trivy;
or a Dependabot alert; or a public disclosure.

1. **Read the CVE.** Score alone (CVSS) doesn't tell you if you're exposed —
   check the affected function and whether we call it.
2. **Determine reachability.**
   - Python: `uv pip show <pkg>` shows what pulled it in. Grep for
     `import <pkg>` and the vulnerable API name.
   - Node: `npm ls <pkg>` shows the dependency chain. Grep the same.
   - If nothing in our code path touches the vulnerable API, we're not
     exposed even if the CVE is CRITICAL. Note that in the ticket + still
     upgrade in the next routine pass.
3. **If exposed, upgrade.**
   - `uv lock --upgrade-package <pkg>` (Python)
   - `npm update <pkg>` (Node)
   - Bump the pin in `pyproject.toml` / `package.json` and commit the lockfile.
4. **If no upgrade available yet** (0-day):
   - Compensating control? (block the API at ingress, feature-flag the calling
     code off, add a WAF rule).
   - If nothing, decide with security lead: run degraded, or take the surface
     down.

## Suspected breach

You have signal that an attacker is in the system — anomalous auth events,
unexpected external egress, unknown DB rows, etc.

1. **Freeze credentials.**
   - Rotate `JWT_SECRET` — this force-logs-out every human + machine.
   - Rotate DB / Redis / Rabbit passwords.
   - Rotate every external API key (Meta, LLM providers).
2. **Snapshot logs BEFORE anything else.** The attacker may still be in the
   system and log-cleanup is a common next step.
   ```
   docker compose logs --since 24h > /tmp/breach-$(date +%s).log
   # + snapshot Postgres audit_logs to a file:
   pg_dump -t audit_logs utl > /tmp/audit-$(date +%s).sql
   ```
3. **Isolate.** Take the affected service off the internet (ingress rule /
   security group / DNS) — don't destroy it, we need forensics.
4. **Involve legal.** Any customer PII involvement means legal decides on
   notification, timing, and jurisdiction. This is not an engineering call.
5. **Do NOT chase the attacker.** Preserve evidence; the incident-response
   vendor (if we have one) or law enforcement takes it from here.

**Reference contacts:** on file with the security lead — not published here to
keep this doc widely readable.
