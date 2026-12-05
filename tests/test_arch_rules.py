"""Tests for ARCH-001 (layering) and ARCH-002 (cycles) evaluators."""

import unittest

from archguard.domain.code_model import CodeModel, CodeModule, ImportEdge
from archguard.domain.findings import RuleStatus
from archguard.domain.rules import (
    ArchitectureRule,
    RuleCategory,
    RuleSeverity,
)
from archguard.domain.repository import RepositoryModel, SourceFile
from archguard.infrastructure.evaluators.cycles import evaluate_cycles
from archguard.infrastructure.evaluators.layering import evaluate_layering
from archguard.config import ArchguardConfig


def _rule(rule_id="ARCH-001", severity=RuleSeverity.ERROR):
    return ArchitectureRule(
        id=rule_id,
        title="t",
        description="d",
        category=RuleCategory.ARCHITECTURE,
        severity=severity,
    )


def _module(path, imports=()):
    return CodeModule(path=path, language="python", imports=tuple(imports))


def _edge(importer, target, line=1, resolved=None):
    return ImportEdge(importer=importer, target=target, line=line, resolved=resolved)


def _repo():
    return RepositoryModel(
        root="/tmp/repo",
        files=[
            SourceFile(path="src/ui/views.py", language="python", size_bytes=1),
            SourceFile(path="src/application/service.py", language="python", size_bytes=1),
            SourceFile(path="src/domain/order.py", language="python", size_bytes=1),
        ],
    )


def _config(ui="src/ui", application="src/application", domain="src/domain"):
    from archguard.config import ArchguardConfig

    return ArchguardConfig(
        layers=(
            ("ui", (ui,)),
            ("application", (application,)),
            ("domain", (domain,)),
        )
    )


class Arch001Tests(unittest.TestCase):
    def test_outward_dependency_violation(self):
        model = CodeModel(
            repository=_repo(),
            modules={
                "src/domain/order.py": _module(
                    "src/domain/order.py",
                    [_edge("src/domain/order.py", "ui.views", 3, "src/ui/views.py")],
                ),
            },
        )
        outcome = evaluate_layering(_rule(), model, _config())
        self.assertEqual(outcome.status, RuleStatus.VIOLATED)
        self.assertEqual(len(outcome.findings), 1)
        f = outcome.findings[0]
        self.assertEqual(f.rule_id, "ARCH-001")
        self.assertEqual(f.severity, RuleSeverity.ERROR)
        self.assertEqual(f.location.path, "src/domain/order.py")
        self.assertEqual(f.location.line, 3)
        self.assertIn("domain", f.message)
        self.assertIn("ui", f.message)
        self.assertIn("src/domain/order.py imports ui.views.", f.evidence)

    def test_inward_dependency_allowed(self):
        model = CodeModel(
            repository=_repo(),
            modules={
                "src/ui/views.py": _module(
                    "src/ui/views.py",
                    [_edge("src/ui/views.py", "application.service", 1, "src/application/service.py")],
                ),
            },
        )
        outcome = evaluate_layering(_rule(), model, _config())
        self.assertEqual(outcome.status, RuleStatus.PASSED)

    def test_same_layer_allowed(self):
        model = CodeModel(
            repository=_repo(),
            modules={
                "src/domain/order.py": _module(
                    "src/domain/order.py",
                    [_edge("src/domain/order.py", "domain.invoice", 1, "src/domain/invoice.py")],
                ),
            },
        )
        outcome = evaluate_layering(_rule(), model, _config())
        self.assertEqual(outcome.status, RuleStatus.PASSED)

    def test_unlayered_file_ignored(self):
        model = CodeModel(
            repository=_repo(),
            modules={
                "src/scripts/tool.py": _module(
                    "src/scripts/tool.py",
                    [_edge("src/scripts/tool.py", "src.domain.order", 1, "src/domain/order.py")],
                ),
            },
        )
        outcome = evaluate_layering(_rule(), model, _config())
        self.assertEqual(outcome.status, RuleStatus.PASSED)
        self.assertIn("unlayered", outcome.detail)

    def test_missing_topology_skipped(self):
        model = CodeModel(repository=_repo())
        outcome = evaluate_layering(_rule(), model, ArchguardConfig())
        self.assertEqual(outcome.status, RuleStatus.SKIPPED)
        self.assertEqual(outcome.detail, "No architecture layer topology configured.")

    def test_multiple_violations(self):
        model = CodeModel(
            repository=_repo(),
            modules={
                "src/domain/order.py": _module(
                    "src/domain/order.py",
                    [
                        _edge("src/domain/order.py", "ui.views", 3, "src/ui/views.py"),
                        _edge("src/domain/order.py", "ui.api", 5, "src/ui/api.py"),
                    ],
                ),
                "src/application/service.py": _module(
                    "src/application/service.py",
                    [_edge("src/application/service.py", "ui.views", 2, "src/ui/views.py")],
                ),
            },
        )
        outcome = evaluate_layering(_rule(), model, _config())
        self.assertEqual(outcome.status, RuleStatus.VIOLATED)
        self.assertEqual(len(outcome.findings), 3)


class Arch002Tests(unittest.TestCase):
    def test_self_cycle(self):
        model = CodeModel(
            repository=_repo(),
            modules={
                "src/a.py": _module(
                    "src/a.py", [_edge("src/a.py", "a", 1, "src/a.py")]
                ),
            },
        )
        outcome = evaluate_cycles(_rule("ARCH-002"), model)
        self.assertEqual(outcome.status, RuleStatus.VIOLATED)
        self.assertEqual(len(outcome.findings), 1)
        self.assertIn("src/a.py", outcome.findings[0].evidence)

    def test_two_node_cycle(self):
        model = CodeModel(
            repository=_repo(),
            modules={
                "src/a.py": _module("src/a.py", [_edge("src/a.py", "b", 1, "src/b.py")]),
                "src/b.py": _module("src/b.py", [_edge("src/b.py", "a", 2, "src/a.py")]),
            },
        )
        outcome = evaluate_cycles(_rule("ARCH-002"), model)
        self.assertEqual(outcome.status, RuleStatus.VIOLATED)
        self.assertEqual(len(outcome.findings), 1)
        self.assertIn("src/a.py -> src/b.py -> src/a.py", outcome.findings[0].evidence)

    def test_three_node_cycle(self):
        model = CodeModel(
            repository=_repo(),
            modules={
                "src/a.py": _module("src/a.py", [_edge("src/a.py", "b", 1, "src/b.py")]),
                "src/b.py": _module("src/b.py", [_edge("src/b.py", "c", 2, "src/c.py")]),
                "src/c.py": _module("src/c.py", [_edge("src/c.py", "a", 3, "src/a.py")]),
            },
        )
        outcome = evaluate_cycles(_rule("ARCH-002"), model)
        self.assertEqual(outcome.status, RuleStatus.VIOLATED)
        self.assertEqual(len(outcome.findings), 1)
        self.assertIn("-> src/a.py", outcome.findings[0].evidence)

    def test_multiple_independent_cycles(self):
        model = CodeModel(
            repository=_repo(),
            modules={
                "src/a.py": _module("src/a.py", [_edge("src/a.py", "b", 1, "src/b.py")]),
                "src/b.py": _module("src/b.py", [_edge("src/b.py", "a", 2, "src/a.py")]),
                "src/c.py": _module("src/c.py", [_edge("src/c.py", "d", 3, "src/d.py")]),
                "src/d.py": _module("src/d.py", [_edge("src/d.py", "c", 4, "src/c.py")]),
            },
        )
        outcome = evaluate_cycles(_rule("ARCH-002"), model)
        self.assertEqual(outcome.status, RuleStatus.VIOLATED)
        self.assertEqual(len(outcome.findings), 2)

    def test_acyclic_graph(self):
        model = CodeModel(
            repository=_repo(),
            modules={
                "src/a.py": _module("src/a.py", [_edge("src/a.py", "b", 1, "src/b.py")]),
                "src/b.py": _module("src/b.py", [_edge("src/b.py", "c", 2, "src/c.py")]),
                "src/c.py": _module("src/c.py", []),
            },
        )
        outcome = evaluate_cycles(_rule("ARCH-002"), model)
        self.assertEqual(outcome.status, RuleStatus.PASSED)

    def test_diamond_not_a_cycle(self):
        model = CodeModel(
            repository=_repo(),
            modules={
                "src/a.py": _module(
                    "src/a.py",
                    [_edge("src/a.py", "b", 1, "src/b.py"), _edge("src/a.py", "c", 2, "src/c.py")],
                ),
                "src/b.py": _module("src/b.py", [_edge("src/b.py", "d", 3, "src/d.py")]),
                "src/c.py": _module("src/c.py", [_edge("src/c.py", "d", 4, "src/d.py")]),
                "src/d.py": _module("src/d.py", []),
            },
        )
        outcome = evaluate_cycles(_rule("ARCH-002"), model)
        self.assertEqual(outcome.status, RuleStatus.PASSED)

    def test_output_deterministic(self):
        model = CodeModel(
            repository=_repo(),
            modules={
                "src/a.py": _module("src/a.py", [_edge("src/a.py", "b", 1, "src/b.py")]),
                "src/b.py": _module("src/b.py", [_edge("src/b.py", "a", 2, "src/a.py")]),
            },
        )
        first = evaluate_cycles(_rule("ARCH-002"), model)
        second = evaluate_cycles(_rule("ARCH-002"), model)
        self.assertEqual(first, second)


if __name__ == "__main__":
    unittest.main()
