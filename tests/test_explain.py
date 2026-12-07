"""Tests for the explain use case and ``archguard explain``."""

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from archguard.application.check import CheckReport
from archguard.application.explain import explain_finding, normalize_path
from archguard.application.reporting import explain_result_to_dict
from archguard.cli import main
from archguard.config import ArchguardConfig
from archguard.domain.code_model import CodeModel, CodeModule, ImportEdge
from archguard.domain.findings import Finding, Location, RuleOutcome, RuleStatus
from archguard.domain.gate import evaluate_gate
from archguard.domain.repository import RepositoryModel, SourceFile
from archguard.domain.rules import (
    ArchitectureRule,
    Policy,
    RuleCategory,
    RuleSeverity,
)

UI = "src/ui/views.py"
DOMAIN = "src/domain/order.py"


def _rule(rule_id):
    return ArchitectureRule(
        id=rule_id,
        title="title",
        description="description",
        category=RuleCategory.ARCHITECTURE,
        severity=RuleSeverity.ERROR,
    )


def _report(*, cycle=False, many_imports=0):
    files = [
        SourceFile(path=UI, language="python", size_bytes=10),
        SourceFile(path=DOMAIN, language="python", size_bytes=10),
    ]
    domain_imports = [ImportEdge(DOMAIN, "src.ui.views", 1, UI)]
    domain_imports.extend(
        ImportEdge(DOMAIN, f"pkg.mod{i}", 2 + i, None)
        for i in range(many_imports)
    )
    modules = {
        UI: CodeModule(path=UI, language="python"),
        DOMAIN: CodeModule(path=DOMAIN, language="python", imports=tuple(domain_imports)),
    }
    if cycle:
        modules[UI] = CodeModule(
            path=UI,
            language="python",
            imports=(ImportEdge(UI, "src.domain.order", 1, DOMAIN),),
        )
    config = ArchguardConfig(
        project_name="demo",
        layers=(("ui", ("src/ui",)), ("domain", ("src/domain",))),
    )
    finding = Finding(
        rule_id="ARCH-001",
        severity=RuleSeverity.ERROR,
        location=Location(path=DOMAIN, line=1),
        message="domain layer depends on the ui layer.",
        evidence="src/domain/order.py -> src/ui/views.py",
        recommendation="Invert the dependency.",
    )
    outcomes = (
        RuleOutcome(rule=_rule("ARCH-001"), status=RuleStatus.VIOLATED, findings=(finding,)),
        RuleOutcome(rule=_rule("ARCH-002"), status=RuleStatus.PASSED),
    )
    return CheckReport(
        config=config,
        repository=RepositoryModel(root="/tmp/repo", files=files),
        policy=Policy(name="default", rules=(_rule("ARCH-001"), _rule("ARCH-002"))),
        code_model=CodeModel(repository=RepositoryModel(root="/tmp/repo", files=files), modules=modules),
        outcomes=outcomes,
        gate=evaluate_gate(outcomes),
    )


class ExplainTests(unittest.TestCase):
    def test_found_returns_context(self):
        result = explain_finding(_report(), "ARCH-001", DOMAIN, 1)
        self.assertTrue(result.found)
        self.assertEqual(result.match_count, 1)
        match = result.matches[0]
        self.assertEqual(match["module"]["path"], DOMAIN)
        self.assertEqual(match["outgoing_edges"][0]["resolved"], UI)
        self.assertEqual(match["outgoing_edges"][0]["target_layer"], "ui")

    def test_line_filter_excludes_other_lines(self):
        result = explain_finding(_report(), "ARCH-001", DOMAIN, 99)
        self.assertFalse(result.found)
        self.assertEqual(result.match_count, 0)

    def test_not_found_returns_available(self):
        result = explain_finding(_report(), "ARCH-001", "src/nope.py")
        self.assertFalse(result.found)
        self.assertEqual(
            result.available[0],
            {"rule_id": "ARCH-001", "path": DOMAIN, "line": 1},
        )

    def test_unknown_rule_is_not_found(self):
        result = explain_finding(_report(), "ARCH-999", DOMAIN)
        self.assertFalse(result.found)
        self.assertEqual(result.match_count, 0)

    def test_incoming_edges_are_reported(self):
        result = explain_finding(_report(cycle=True), "ARCH-001", DOMAIN)
        incoming = result.matches[0]["incoming_edges"]
        self.assertEqual([edge["importer"] for edge in incoming], [UI])
        self.assertEqual(incoming[0]["importer_layer"], "ui")

    def test_cycle_context_for_arch_002(self):
        report = _report(cycle=True)
        cycle_finding = Finding(
            rule_id="ARCH-002",
            severity=RuleSeverity.ERROR,
            location=Location(path=UI, line=None),
            message="Circular dependency.",
            evidence="src/ui/views.py -> src/domain/order.py -> src/ui/views.py",
        )
        outcome = RuleOutcome(
            rule=_rule("ARCH-002"),
            status=RuleStatus.VIOLATED,
            findings=(cycle_finding,),
        )
        report = CheckReport(
            config=report.config,
            repository=report.repository,
            policy=report.policy,
            code_model=report.code_model,
            outcomes=(report.outcomes[0], outcome),
            gate=report.gate,
        )
        result = explain_finding(report, "ARCH-002", UI)
        self.assertTrue(result.found)
        cycle = result.matches[0]["cycle"]
        self.assertEqual(set(cycle), {UI, DOMAIN})
        self.assertEqual(cycle[0], cycle[-1])

    def test_edges_are_bounded(self):
        result = explain_finding(_report(many_imports=150), "ARCH-001", DOMAIN)
        self.assertEqual(len(result.matches[0]["outgoing_edges"]), 100)

    def test_path_normalization(self):
        self.assertEqual(normalize_path(".\\src\\ui\\views.py"), "src/ui/views.py")
        result = explain_finding(_report(), "arch-001", "./src/domain/order.py")
        self.assertTrue(result.found)

    def test_serialization_shape(self):
        payload = explain_result_to_dict(
            explain_finding(_report(), "ARCH-001", DOMAIN), project="demo"
        )
        self.assertEqual(payload["schema_version"], 1)
        self.assertTrue(payload["found"])
        self.assertEqual(payload["project"], "demo")
        self.assertIn("coverage", payload)


class ExplainCliTests(unittest.TestCase):
    def _run(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = main(list(argv))
            except SystemExit as exc:
                code = int(exc.code or 0)
        return code, out.getvalue(), err.getvalue()

    def _repo(self, root):
        (root / "src" / "domain").mkdir(parents=True)
        (root / "src" / "ui").mkdir(parents=True)
        (root / "src" / "domain" / "order.py").write_text("from src.ui import views\n")
        (root / "src" / "ui" / "views.py").write_text("x = 1\n")
        (root / "archguard.toml").write_text(
            '[project]\nname = "v"\n\n[architecture.layers]\n'
            'ui = ["src/ui"]\ndomain = ["src/domain"]\n'
        )

    def test_json_shape_and_exit_0(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._repo(Path(tmp))
            code, out, _ = self._run(
                "explain", tmp, "--rule", "ARCH-001",
                "--path", "src/domain/order.py", "--format", "json",
            )
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertTrue(payload["found"])
        self.assertEqual(payload["rule_id"], "ARCH-001")

    def test_not_found_still_exits_0(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._repo(Path(tmp))
            code, out, _ = self._run(
                "explain", tmp, "--rule", "ARCH-001",
                "--path", "src/ui/views.py", "--format", "json",
            )
        self.assertEqual(code, 0)
        self.assertFalse(json.loads(out)["found"])

    def test_missing_repository_exits_2(self):
        code, _, err = self._run(
            "explain", "does-not-exist", "--rule", "ARCH-001", "--path", "a.py"
        )
        self.assertEqual(code, 2)
        self.assertIn("not a directory", err)


if __name__ == "__main__":
    unittest.main()
