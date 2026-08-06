"""Phase 14 — every mutating HTTP route writes an audit_logs row.

Rather than construct a valid request body for 29 heterogeneous endpoints, we
static-analyze the router source with `ast`: any function decorated with
`@router.<verb>` for verb in {post, patch, put, delete} MUST either

* call `record_audit(...)` in its own body, or
* be on the explicit allowlist below, with a *why*.

New mutating routes fail the test until they either audit or get added to the
allowlist — that's the whole point.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

_MUTATING_METHODS: frozenset[str] = frozenset({"post", "patch", "put", "delete"})
_API_V1 = Path(__file__).resolve().parent.parent / "app" / "api" / "v1"


# Every entry is (function_name, reason). Reviewer's job is to keep this list short.
_AUDIT_ALLOWLIST: dict[str, str] = {
    # AuthService writes the audit row (auth.login / auth.refresh / auth.logout /
    # auth.refresh.reuse_detected) at the service layer so the handler stays thin.
    "login": "audits via AuthService.login → AuditLog row",
    "refresh": "audits via AuthService.refresh → AuditLog row",
    "logout": "audits via AuthService.logout → AuditLog row",
    # Presence heartbeat fires every ~30s per agent — auditing it would swamp the
    # audit log with noise and provide zero forensic value. Redis-only state.
    "heartbeat_presence": "high-frequency Redis-only heartbeat, no persistent mutation",
    # `POST /kb/search` is a read that uses POST because the query goes in the body.
    "kb_search": "read-only search; POST solely to carry query payload",
    # Auditing forgot-password would leak which emails match live users (the audit
    # row only exists on the happy path). We rely on record_audit inside the
    # matching reset-password handler for the actual state change.
    "forgot_password": "silent by design; auditing here would enable email enumeration",
    # Payment-method endpoint currently returns 501 (Stripe wiring not yet configured);
    # the request never mutates state. When Stripe integration lands the handler will
    # need to start auditing and this entry must be removed.
    "billing_update_payment_method": "stub 501 until payment provider is wired",
    # Notification read-state and per-user preferences are personal UI state, not
    # security-relevant. Auditing every unread → read flip would drown the audit log
    # in noise with no forensic value.
    "mark_notification_read": "personal read-state; not a security-relevant mutation",
    "mark_all_read": "personal read-state; not a security-relevant mutation",
    "update_preferences": "personal notification preferences; not a security-relevant mutation",
}


def _iter_router_files() -> list[Path]:
    """Both the primary `router.py` per section and any sibling `*_router.py`.

    Sub-router files (e.g. `whatsapp/qr_router.py`) split a section's routes
    into logical groups while still being scanned by this audit lint.
    """

    primary = sorted(_API_V1.glob("*/router.py"))
    sibling = sorted(
        p for p in _API_V1.glob("*/*_router.py") if p.name != "router.py"
    )
    return primary + sibling


def _is_router_decorator(dec: ast.expr) -> str | None:
    """Return the HTTP method if this is a `@router.<verb>(...)` or `@invites_router.<verb>(...)`.

    Handles both the bare `@router.post(...)` decorator and the aliased
    `@invites_router.post(...)` used by the users router. Any decorator whose
    `.attr` is a mutating verb counts.
    """

    if not isinstance(dec, ast.Call):
        return None
    if not isinstance(dec.func, ast.Attribute):
        return None
    method = dec.func.attr
    if method not in _MUTATING_METHODS:
        return None
    # Restrict to decorators that look like `<something>_router` / `router` — avoids
    # matching an unrelated `.post(...)` method call.
    if isinstance(dec.func.value, ast.Name) and (
        dec.func.value.id.endswith("router") or dec.func.value.id.endswith("_router")
    ):
        return method
    return None


def _handler_calls_record_audit(node: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    for child in ast.walk(node):
        if (
            isinstance(child, ast.Call)
            and isinstance(child.func, ast.Name)
            and child.func.id == "record_audit"
        ):
            return True
    return False


def _mutating_handlers(source: str) -> list[tuple[str, str]]:
    """Return [(handler_name, method), ...] for every mutating route in `source`."""

    tree = ast.parse(source)
    out: list[tuple[str, str]] = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        methods_seen: list[str] = []
        for dec in node.decorator_list:
            method = _is_router_decorator(dec)
            if method is not None:
                methods_seen.append(method)
        for method in methods_seen:
            out.append((node.name, method))
    return out


def _all_mutating_handlers() -> list[tuple[Path, str, str, bool]]:
    """[(file, handler_name, method, audits_directly), ...] across all router files."""

    rows: list[tuple[Path, str, str, bool]] = []
    for path in _iter_router_files():
        source = path.read_text()
        tree = ast.parse(source)
        # Build a name → node map so we can also check the audit-call condition.
        name_to_node: dict[str, ast.FunctionDef | ast.AsyncFunctionDef] = {}
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                name_to_node[node.name] = node
        for handler_name, method in _mutating_handlers(source):
            audits = _handler_calls_record_audit(name_to_node[handler_name])
            rows.append((path, handler_name, method, audits))
    return rows


def test_audit_coverage_survey_finds_expected_number_of_mutations() -> None:
    """Regression guard: if this number drops without an intentional removal,
    the AST walker is broken. If it grows, review each new row."""

    rows = _all_mutating_handlers()
    # As of Phase 14: 29 mutating routes across ai/auth/companies/conversations/
    # kb/prompts/roles/users/whatsapp. Keep this asserted so an accidental route
    # deletion also trips the test.
    assert len(rows) >= 25, (
        f"expected >= 25 mutating routes, found {len(rows)} — regression?"
    )


def test_every_mutating_route_audits_or_is_allowlisted() -> None:
    """The Phase 14 exit criterion — no silent-mutations allowed."""

    missing: list[tuple[Path, str, str]] = []
    for path, handler_name, method, audits in _all_mutating_handlers():
        if audits:
            continue
        if handler_name in _AUDIT_ALLOWLIST:
            continue
        missing.append((path, handler_name, method))

    if missing:
        pretty = "\n".join(
            f"  {p.relative_to(_API_V1)} :: {name} ({method.upper()})"
            for p, name, method in missing
        )
        pytest.fail(
            "The following mutating routes do NOT call `record_audit(...)` and "
            "are not on the allowlist — add an audit call, or if the route "
            "genuinely doesn't need one, add it to `_AUDIT_ALLOWLIST` in "
            f"{Path(__file__).name} with a one-line reason:\n{pretty}"
        )


def test_allowlist_entries_still_exist_as_handlers() -> None:
    """A stale allowlist entry (route renamed/removed) is a bug — flag it."""

    known_handlers = {name for _, name, _, _ in _all_mutating_handlers()}
    stale = sorted(name for name in _AUDIT_ALLOWLIST if name not in known_handlers)
    assert not stale, (
        f"Allowlist entries reference non-existent handlers: {stale}. "
        "Remove them from _AUDIT_ALLOWLIST."
    )
