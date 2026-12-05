"""Tests for the check_repository application use case."""

import unittest
from unittest.mock import MagicMock

from archguard.application.check import check_repository
from archguard.config import ArchguardConfig, ConfigError
from archguard.domain.code_model import CodeModel, CodeModule, ImportEdge
from archguard.domain.findings import (
    Finding,
    Location,
    RuleOutcome,
    RuleStatus,
    severity_rank,
)
from archguard.domain.repository import RepositoryModel, SourceFile
from archguard.domain.rules import (
    ArchitectureRule,
    EvaluationMode,
    RuleCategory,
    RuleSeverity,
)


def _rule(rule_id, severity=RuleSeverity.ERROR, enabled=True, evaluation=EvaluationMode.DETERMINISTIC):
    return ArchitectureRule(
        id=rule_id,
        title="t",
        description="d",
        category=RuleCategory.ARCHITECTURE,
        severity=severity,
        evaluation=evaluation,
        enabled=enabled,
    )


def _finding(rule_id, severity=RuleSeverity.ERROR):
    return Finding(
        rule_id=rule_id,
        severity=severity,
        location=Location(path="src/x.py", line=1),
        message="m",
        evidence="e",
    )


class FakeReader:
    def __init__(self, model):
        self.model = model

    def read(self, root):
        return self.model


class FakeExtractor:
    def __init__(self, result):
        self.result = result

    def extract_repository(self, repository, extractor):  # not used
        return self.result


def _make_code_model(modules=None):
    return CodeModel(
        repository=RepositoryModel(root="/tmp/repo", files=[]),
        modules=modules or {},
    )


class CheckRepositoryTests(unittest.TestCase):
    def setUp(self):
        self.model = RepositoryModel(
            root="/tmp/repo",
            files=[SourceFile(path="src/a.py", language="python", size_bytes=1)],
        )
        self.code_model = _make_code_model({
            "src/a.py": CodeModule(path="src/a.py", language="python"),
        })

    def _run(self, **overrides):
        kwargs = dict(
            repo_root="/tmp/repo",
            config=ArchguardConfig(),
            reader=FakeReader(self.model),
            extractors={},
            evaluators={},
        )
        kwargs.update(overrides)
        return check_repository(**kwargs)

    def test_clean_repository_passes(self):
        report = self._run(
            policy=MagicMock(
                rules=[_rule("R1")],
                enabled_rules=[_rule("R1")],
            ),
            evaluators={"R1": lambda rule, model, config: RuleOutcome(
                rule=rule, status=RuleStatus.PASSED
            )},
        )
        self.assertEqual(report.gate.result, "PASS")
        self.assertEqual(report.gate.finding_count, 0)

    def test_violation_fails_gate(self):
        report = self._run(
            policy=MagicMock(
                rules=[_rule("ARCH-001")],
                enabled_rules=[_rule("ARCH-001")],
            ),
            evaluators={"ARCH-001": lambda rule, model, config: RuleOutcome(
                rule=rule,
                status=RuleStatus.VIOLATED,
                findings=(_finding("ARCH-001", RuleSeverity.ERROR),),
            )},
        )
        self.assertEqual(report.gate.result, "FAIL")
        self.assertEqual(report.gate.finding_count, 1)

    def test_llm_assisted_rule_skipped(self):
        rule = _rule("SOLID-001", evaluation=EvaluationMode.LLM_ASSISTED)
        report = self._run(
            policy=MagicMock(rules=[rule], enabled_rules=[rule]),
            evaluators={},
        )
        outcome = report.outcomes[0]
        self.assertEqual(outcome.status, RuleStatus.SKIPPED)

    def test_manual_rule_skipped(self):
        rule = _rule("MID-001", evaluation=EvaluationMode.MANUAL)
        report = self._run(
            policy=MagicMock(rules=[rule], enabled_rules=[rule]),
            evaluators={},
        )
        self.assertEqual(report.outcomes[0].status, RuleStatus.SKIPPED)

    def test_disabled_rule_skipped(self):
        rule = _rule("R1", enabled=False)
        report = self._run(
            policy=MagicMock(rules=[rule], enabled_rules=[]),
            evaluators={},
        )
        self.assertEqual(report.outcomes[0].status, RuleStatus.SKIPPED)

    def test_no_evaluator_skipped(self):
        report = self._run(
            policy=MagicMock(rules=[_rule("R1")], enabled_rules=[_rule("R1")]),
            evaluators={},
        )
        self.assertEqual(report.outcomes[0].status, RuleStatus.SKIPPED)
        self.assertIn("no registered deterministic evaluator", report.outcomes[0].detail)

    def test_evaluator_exception_becomes_rule_error(self):
        def boom(rule, model, config):
            raise RuntimeError("kaboom")

        report = self._run(
            policy=MagicMock(rules=[_rule("R1")], enabled_rules=[_rule("R1")]),
            evaluators={"R1": boom},
        )
        outcome = report.outcomes[0]
        self.assertEqual(outcome.status, RuleStatus.ERROR)
        self.assertIn("kaboom", outcome.detail)

    def test_evaluator_error_not_disguised_as_pass(self):
        def boom(rule, model, config):
            raise ValueError("bad")

        report = self._run(
            policy=MagicMock(rules=[_rule("R1")], enabled_rules=[_rule("R1")]),
            evaluators={"R1": boom},
        )
        # Gate may still PASS (no findings) but error_rule_count > 0.
        self.assertEqual(report.gate.error_rule_count, 1)
        self.assertEqual(report.outcomes[0].status, RuleStatus.ERROR)

    def test_stats_shape(self):
        report = self._run(
            policy=MagicMock(rules=[], enabled_rules=[]),
            evaluators={},
        )
        self.assertIn("module_count", report.stats)
        self.assertIn("finding_count", report.stats)
        self.assertIn("extraction_warning_count", report.stats)

    def test_extraction_warnings_visible(self):
        warning = MagicMock(path="src/bad.py", reason="syntax error")
        # Use a real extractor that produces a warning by pointing at a temp dir
        import tempfile
        from pathlib import Path
        from archguard.infrastructure.extractors.python_imports import PythonImportExtractor

        tmp = Path(tempfile.mkdtemp())
        (tmp / "broken.py").write_text("def :\n")
        repo_model = RepositoryModel(
            root=str(tmp),
            files=[SourceFile(path="broken.py", language="python", size_bytes=1)],
        )
        report = check_repository(
            tmp,
            config=ArchguardConfig(),
            reader=FakeReader(repo_model),
            extractors={"python": PythonImportExtractor(tmp)},
            evaluators={},
            policy=MagicMock(rules=[], enabled_rules=[]),
        )
        self.assertEqual(report.stats["extraction_warning_count"], 1)
        self.assertIn("syntax error", report.extraction_warnings[0].reason)


if __name__ == "__main__":
    unittest.main()
