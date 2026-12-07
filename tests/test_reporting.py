"""Tests for the versioned JSON contract (S1)."""

import json
import re
import tempfile
import unittest
from pathlib import Path

from archguard.application.analyze import AnalysisReport
from archguard.application.check import CheckReport
from archguard.application.reporting import (
    SCHEMA_VERSION,
    analysis_report_to_dict,
    canonical_json,
    check_report_to_dict,
    config_fingerprint,
    coverage_for,
    exit_code_for,
    rules_to_dict,
)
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

try:  # unittest discover imports test modules from the tests directory
    from golden_support import (
        FIXTURES,
        GOLDEN_DIR,
        build_fixture,
        golden_payload,
        golden_text,
    )
except ModuleNotFoundError:  # pragma: no cover - package-style invocation
    from tests.golden_support import (
        FIXTURES,
        GOLDEN_DIR,
        build_fixture,
        golden_payload,
        golden_text,
    )


def _rule(
    rule_id: str = "R1",
    severity: RuleSeverity = RuleSeverity.ERROR,
) -> ArchitectureRule:
    return ArchitectureRule(
        id=rule_id,
        title="t",
        description="d",
        category=RuleCategory.ARCHITECTURE,
        severity=severity,
    )


def _finding(
    rule_id: str = "R1", path: str = "src/a.py", line: int = 1
) -> Finding:
    return Finding(
        rule_id=rule_id,
        severity=RuleSeverity.ERROR,
        location=Location(path=path, line=line),
        message="m",
        evidence="e",
    )


def _make_report(
    *,
    config: ArchguardConfig | None = None,
    repository: RepositoryModel | None = None,
    policy: Policy | None = None,
    code_model: CodeModel | None = None,
    outcomes: tuple[RuleOutcome, ...] = (),
    warnings: tuple = (),
    capabilities: dict | None = None,
) -> CheckReport:
    repository = repository or RepositoryModel(root="/tmp/repo", files=[])
    code_model = code_model or CodeModel(repository=repository)
    policy = policy or Policy(name="test", rules=[])
    return CheckReport(
        config=config or ArchguardConfig(),
        repository=repository,
        policy=policy,
        code_model=code_model,
        outcomes=outcomes,
        gate=evaluate_gate(outcomes),
        extraction_warnings=warnings,
        capabilities=capabilities or {},
    )


class CanonicalJsonTests(unittest.TestCase):
    def test_sorted_and_compact(self):
        self.assertEqual(
            canonical_json({"b": 1, "a": 2}), '{"a":2,"b":1}'
        )

    def test_utf8_preserved(self):
        self.assertIn("é", canonical_json({"name": "café"}))


class ConfigFingerprintTests(unittest.TestCase):
    def test_stable_and_content_addressed(self):
        config = ArchguardConfig(
            project_name="p", layers=(("app", ("src",)),)
        )
        policy = Policy(name="default", rules=[_rule()])
        first = config_fingerprint(config, policy)
        second = config_fingerprint(config, policy)
        self.assertEqual(first, second)
        self.assertRegex(first, re.compile(r"^sha256:[0-9a-f]{64}$"))

    def test_layers_and_rules_change_the_hash(self):
        policy = Policy(name="default", rules=[_rule()])
        base = ArchguardConfig(project_name="p")
        layered = ArchguardConfig(
            project_name="p", layers=(("app", ("src",)),)
        )
        warning_rule = Policy(
            name="default", rules=[_rule(severity=RuleSeverity.WARNING)]
        )
        self.assertNotEqual(
            config_fingerprint(base, policy),
            config_fingerprint(layered, policy),
        )
        self.assertNotEqual(
            config_fingerprint(base, policy),
            config_fingerprint(base, warning_rule),
        )


class ExitCodeTests(unittest.TestCase):
    def test_pass_fail_and_error(self):
        rule = _rule()
        passed = RuleOutcome(rule=rule, status=RuleStatus.PASSED)
        violated = RuleOutcome(
            rule=rule,
            status=RuleStatus.VIOLATED,
            findings=(_finding(),),
        )
        errored = RuleOutcome(
            rule=rule, status=RuleStatus.ERROR, detail="boom"
        )
        policy = Policy(name="p", rules=[rule])
        self.assertEqual(
            exit_code_for(_make_report(policy=policy, outcomes=(passed,))), 0
        )
        self.assertEqual(
            exit_code_for(_make_report(policy=policy, outcomes=(violated,))), 1
        )
        error_report = _make_report(policy=policy, outcomes=(errored,))
        self.assertEqual(error_report.gate.result, "PASS")
        self.assertEqual(exit_code_for(error_report), 3)


class CoverageTests(unittest.TestCase):
    def test_groups_by_language_and_reports_not_analyzed(self):
        repository = RepositoryModel(
            root="/tmp/repo",
            files=[
                SourceFile(path="src/a.py", language="python", size_bytes=10),
                SourceFile(
                    path="web/app.ts", language="typescript", size_bytes=10
                ),
                SourceFile(path="README.md", language="unknown", size_bytes=10),
            ],
        )
        code_model = CodeModel(
            repository=repository,
            modules={
                "src/a.py": CodeModule(
                    path="src/a.py",
                    language="python",
                    imports=(
                        ImportEdge(
                            importer="src/a.py",
                            target="src.b",
                            line=1,
                            resolved="src/b.py",
                        ),
                    ),
                )
            },
        )
        report = _make_report(
            config=ArchguardConfig(
                project_name="p", layers=(("app", ("src",)),)
            ),
            repository=repository,
            code_model=code_model,
            # Pinned capabilities: typescript has no working extractor here,
            # so this stays a not-analyzed case even as real support grows.
            capabilities={"python": {"tier": 1, "available": True}},
        )

        coverage = coverage_for(report)
        self.assertEqual(set(coverage["languages"]), {"python", "typescript"})
        self.assertEqual(
            coverage["languages"]["python"],
            {
                "files": 1,
                "modules": 1,
                "edges": 1,
                "resolved": 1,
                "unresolved": 0,
                "tier": 1,
            },
        )
        self.assertEqual(
            coverage["languages"]["typescript"],
            {
                "files": 1,
                "modules": 0,
                "edges": 0,
                "resolved": 0,
                "unresolved": 0,
                "tier": None,
            },
        )
        self.assertEqual(coverage["not_analyzed"], {"typescript": 1})
        self.assertFalse(coverage["complete"])
        self.assertTrue(coverage["topology_configured"])
        self.assertEqual(coverage["files_outside_layers"], 1)
        self.assertEqual(coverage["resolution_rate"], 1.0)


class CheckPayloadTests(unittest.TestCase):
    def _violated_report(self) -> CheckReport:
        rule = _rule()
        outcome = RuleOutcome(
            rule=rule,
            status=RuleStatus.VIOLATED,
            findings=(
                _finding(line=3),
                _finding(line=1),
            ),
        )
        return _make_report(
            repository=RepositoryModel(
                root="/tmp/repo",
                files=[
                    SourceFile(
                        path="src/a.py", language="python", size_bytes=1
                    )
                ],
            ),
            policy=Policy(name="p", rules=[rule]),
            outcomes=(outcome,),
        )

    def test_contract_fields_and_finding_order(self):
        payload = check_report_to_dict(
            self._violated_report(), config_source="archguard.toml"
        )
        for key in (
            "schema_version",
            "engine",
            "project",
            "config",
            "policy",
            "repository",
            "code_model",
            "coverage",
            "stats",
            "gate",
            "exit_code",
            "findings",
            "outcomes",
            "truncated",
        ):
            self.assertIn(key, payload)
        self.assertEqual(payload["schema_version"], SCHEMA_VERSION)
        self.assertEqual(payload["engine"]["name"], "archguard")
        self.assertEqual(payload["config"]["source"], "archguard.toml")
        self.assertEqual(payload["exit_code"], 1)
        self.assertEqual(
            [finding["location"]["line"] for finding in payload["findings"]],
            [1, 3],
        )
        self.assertFalse(payload["truncated"])
        self.assertEqual(
            payload["stats"]["files_outside_layers"], 0
        )

    def test_compact_omits_unbounded_lists(self):
        report = self._violated_report()
        full = check_report_to_dict(report)
        compact = check_report_to_dict(report, compact=True)
        self.assertIn("directories", full["repository"])
        self.assertIn("modules", full["code_model"])
        self.assertNotIn("directories", compact["repository"])
        self.assertNotIn("modules", compact["code_model"])
        self.assertTrue(compact["findings"])
        self.assertTrue(compact["outcomes"])

    def test_max_findings_truncates_without_losing_counts(self):
        payload = check_report_to_dict(
            self._violated_report(), max_findings=1
        )
        self.assertEqual(len(payload["findings"]), 1)
        self.assertTrue(payload["truncated"])
        self.assertEqual(payload["gate"]["finding_count"], 2)
        self.assertEqual(payload["stats"]["finding_count"], 2)


class AnalysisAndRulesPayloadTests(unittest.TestCase):
    def test_analysis_payload_has_provenance(self):
        report = AnalysisReport(
            repository=RepositoryModel(root="/tmp/repo", files=[]),
            config=ArchguardConfig(project_name="p"),
            policy=Policy(name="p", rules=[]),
        )
        payload = analysis_report_to_dict(
            report, policy_source="builtin:default"
        )
        self.assertEqual(payload["schema_version"], SCHEMA_VERSION)
        self.assertEqual(payload["engine"]["name"], "archguard")
        self.assertEqual(payload["policy_source"], "builtin:default")
        self.assertEqual(payload["project"], "p")

    def test_rules_payload_has_provenance(self):
        payload = rules_to_dict(
            Policy(name="default", rules=[_rule()]), "builtin:default"
        )
        self.assertEqual(payload["schema_version"], SCHEMA_VERSION)
        self.assertEqual(payload["engine"]["name"], "archguard")
        self.assertEqual(payload["source"], "builtin:default")
        self.assertEqual(payload["rules"][0]["id"], "R1")


class GoldenContractTests(unittest.TestCase):
    EXPECTED = {
        "check_clean": ("PASS", 0, "passed", True),
        "check_layer_violation": ("FAIL", 1, "violated", True),
        "check_cycle": ("FAIL", 1, "skipped", True),
        "check_no_topology": ("PASS", 0, "skipped", True),
        "check_syntax_warning": ("PASS", 0, "skipped", False),
    }

    def test_golden_files_match(self):
        self.assertEqual(len(FIXTURES), 5)
        for name in FIXTURES:
            with self.subTest(fixture=name), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                build_fixture(name, root)
                payload = golden_payload(name, root)

                expected_file = GOLDEN_DIR / f"{name}.json"
                self.assertTrue(
                    expected_file.is_file(), f"missing golden {expected_file}"
                )
                self.assertEqual(
                    golden_text(payload),
                    expected_file.read_text(encoding="utf-8"),
                )

                gate_result, exit_code, arch_status, complete = self.EXPECTED[name]
                self.assertEqual(payload["gate"]["result"], gate_result)
                self.assertEqual(payload["exit_code"], exit_code)
                self.assertEqual(payload["coverage"]["complete"], complete)
                outcomes = {
                    outcome["rule_id"]: outcome["status"]
                    for outcome in payload["outcomes"]
                }
                self.assertEqual(outcomes["ARCH-001"], arch_status)
                self.assertEqual(payload["schema_version"], SCHEMA_VERSION)

    def test_golden_json_is_machine_readable(self):
        for name in FIXTURES:
            with self.subTest(fixture=name):
                text = (GOLDEN_DIR / f"{name}.json").read_text(
                    encoding="utf-8"
                )
                payload = json.loads(text)
                self.assertEqual(payload["engine"]["version"], "<VERSION>")
                self.assertEqual(payload["repository"]["root"], "<ROOT>")


if __name__ == "__main__":
    unittest.main()
