"""Deterministic evals: engine behavior on fixtures, no model involved."""
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))
os.environ["ARCHGUARD_ALLOWED_ROOTS"] = str(REPO_ROOT / "evals" / "fixtures")

import yaml  # noqa: E402
from archguard_mcp.tools import call_tool  # noqa: E402

CASES = yaml.safe_load((REPO_ROOT / "evals" / "cases.yaml").read_text())["fixtures"]
failures = []


def check(cond, label, detail=""):
    status = "ok" if cond else "FAIL"
    print(f"[{status}] {label} {detail}")
    if not cond:
        failures.append(label)


def outcomes_map(payload):
    return {o["rule_id"]: o["status"] for o in payload["outcomes"]}


for case in CASES:
    name = case["name"]
    root = str(REPO_ROOT / "evals" / "fixtures" / name)
    payload = call_tool("check_repository", {"root": root})
    if "error_code" in case:
        check(not payload.get("ok", True), name, "expected error")
        check(payload.get("error", {}).get("code") == case["error_code"], name, "error code")
        continue
    check(payload.get("ok") is True, name, "ok:true")
    check(payload.get("exit_code") == case["exit_code"], name, "exit code")
    check(payload.get("gate", {}).get("result") == case["gate"], name, "gate")
    check(len(payload.get("findings", [])) == case.get("finding_count", 0), name, "finding count")
    for i, exp in enumerate(case.get("findings", [])):
        got = payload["findings"][i]
        check(got["rule_id"] == exp["rule_id"], name, "finding rule")
        check(got["location"]["path"] == exp["path"], name, "finding path")
        check(got["location"]["line"] == exp["line"], name, "finding line")
    for rid, status in case.get("outcomes", {}).items():
        check(outcomes_map(payload).get(rid) == status, name, f"outcome {rid}={status}")
    cov = case.get("coverage", {})
    if "complete" in cov:
        check(payload["coverage"]["complete"] is cov["complete"], name, "coverage.complete")
    if "not_analyzed" in cov:
        check(payload["coverage"]["not_analyzed"] == cov["not_analyzed"], name, "not_analyzed")
    if "extraction_warnings" in cov:
        check(len(payload["coverage"]["extraction_warnings"]) == cov["extraction_warnings"], name, "warnings")
    if "files_outside_layers" in cov:
        check(payload["coverage"]["files_outside_layers"] == cov["files_outside_layers"], name, "outside layers")
    if "unresolved_edges" in case:
        check(payload["code_model"]["unresolved_edge_count"] == case["unresolved_edges"], name, "unresolved")

# Synthetic checks that need no extra fixture.
from unittest.mock import patch  # noqa: E402
from archguard.infrastructure.composition import default_evaluators as _real_evals


def _boom(rule, model, config):
    raise RuntimeError("eval exploded")


def _broken():
    evs = _real_evals()
    evs["ARCH-001"] = _boom
    return evs


with patch("archguard_mcp.tools.default_evaluators", _broken):
    p3 = call_tool("check_repository", {"root": str(REPO_ROOT / "evals" / "fixtures" / "clean-layered")})
    check(p3.get("ok") is True, "exit-3", "ok:true")
    check(p3.get("exit_code") == 3, "exit-3", "exit code 3")
    check(p3.get("gate", {}).get("error_rule_count", 0) >= 1, "exit-3", "error count")

p_trunc = call_tool(
    "check_repository",
    {"root": str(REPO_ROOT / "evals" / "fixtures" / "layer-violation"), "max_findings": 1},
)
check(p_trunc.get("truncated") is True or p_trunc.get("stats", {}).get("finding_count", 0) <= 1, "truncation", "flag")

p_exp = call_tool(
    "explain_finding",
    {
        "root": str(REPO_ROOT / "evals" / "fixtures" / "layer-violation"),
        "rule_id": "ARCH-001",
        "path": "src/domain/order.py",
    },
)
check(p_exp.get("ok") is True and p_exp.get("found") is True, "explain", "found")
check(p_exp.get("matches", [{}])[0].get("finding", {}).get("rule_id") == "ARCH-001", "explain", "rule")

print(f"\n{len(failures)} failures")
sys.exit(1 if failures else 0)