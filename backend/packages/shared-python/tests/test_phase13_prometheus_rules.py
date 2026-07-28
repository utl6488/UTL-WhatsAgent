"""Phase 13 — Prometheus SLO rule file is structurally valid + wired.

We validate structure (every alert has expr + severity + summary) rather than
executing PromQL locally — that would require a real Prometheus binary. The
runbook contract is that a live `promtool check rules` runs in CI too; this
test is the pre-commit guard.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

# The rule file lives outside the shared-python package. Reach up to the repo root.
_REPO_ROOT = Path(__file__).resolve().parents[3]
_RULE_FILE = _REPO_ROOT / "infra" / "prometheus" / "rules" / "slo.yml"
_PROM_CONFIG = _REPO_ROOT / "infra" / "prometheus" / "prometheus.yml"


def test_rule_file_parses_and_declares_groups() -> None:
    assert _RULE_FILE.exists(), f"missing rule file: {_RULE_FILE}"
    parsed = yaml.safe_load(_RULE_FILE.read_text())
    assert isinstance(parsed, dict)
    groups = parsed.get("groups") or []
    assert len(groups) >= 3, "expected multiple SLO groups"

    for group in groups:
        assert group.get("name")
        assert group.get("rules")


@pytest.mark.parametrize(
    "alert_name",
    [
        "WebhookLatencyBurnFast",
        "AIWorkerEndToEndLatencyBurn",
        "DlqGrowingSustained",
        "SyntheticSlowQuery",
    ],
)
def test_each_headline_alert_has_expected_shape(alert_name: str) -> None:
    parsed = yaml.safe_load(_RULE_FILE.read_text())
    all_rules = [rule for group in parsed["groups"] for rule in group["rules"]]
    matching = [r for r in all_rules if r.get("alert") == alert_name]
    assert len(matching) == 1, f"missing or duplicated alert: {alert_name}"

    rule = matching[0]
    assert rule.get("expr"), f"{alert_name} missing expr"
    assert isinstance(rule.get("labels"), dict)
    assert "severity" in rule["labels"]
    assert isinstance(rule.get("annotations"), dict)
    assert rule["annotations"].get("summary"), f"{alert_name} missing summary"


def test_prometheus_yaml_loads_rule_directory() -> None:
    """Config must include our rules/ path so a live Prometheus scrapes them."""

    parsed = yaml.safe_load(_PROM_CONFIG.read_text())
    rule_files = parsed.get("rule_files") or []
    assert any("rules" in path for path in rule_files), (
        f"prometheus.yml doesn't wire the rules dir: {rule_files}"
    )
