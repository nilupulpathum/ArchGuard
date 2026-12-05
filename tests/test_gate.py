"""Tests for the policy gate."""

import unittest

from archguard.domain.findings import (
    Finding,
    Location,
    RuleOutcome,
    RuleStatus,
)
from archguard.domain.gate import GateReport, evaluate_gate
from archguard.domain.rules import (
    ArchitectureRule,
    RuleCategory,
    RuleSeverity,
)


def _rule(rule_id):
    return ArchitectureRule(
        id=rule_id,
        title="t",
        description="d",
        category=RuleCategory.ARCHITECTURE,
    )


def _finding(rule_id, severity, line=1):
    return Finding(
        rule_id=rule_id,
        severity=severity,
        location=Location(path="src/x.py", line=line),
        message="m",
        evidence="e",
    )


def _outcome(rule_id, status, findings=(), detail=""):
    return RuleOutcome(
        rule=_rule(rule_id),
        status=status,
        findings=tuple(findings),
        detail=detail,
    )


class GateTests(unittest.TestCase):
    def test_all_passed_below_threshold(self):
        outcomes = [
            _outcome("R1", RuleStatus.PASSED),
            _outcome("R2", RuleStatus.VIOLATED, [_finding("R2", RuleSeverity.INFO)]),
        ]
        report = evaluate_gate(outcomes, fail_on=RuleSeverity.ERROR)
        self.assertTrue(report.passed)
        self.assertEqual(report.result, "PASS")
        self.assertEqual(report.threshold, RuleSeverity.ERROR)
        self.assertEqual(report.highest_severity, RuleSeverity.INFO)
        self.assertEqual(report.finding_count, 1)
        self.assertEqual(report.evaluated_rule_count, 2)
        self.assertEqual(report.skipped_rule_count, 0)

    def test_finding_at_threshold_fails(self):
        outcomes = [
            _outcome("R1", RuleStatus.VIOLATED, [_finding("R1", RuleSeverity.ERROR)]),
        ]
        report = evaluate_gate(outcomes, fail_on=RuleSeverity.ERROR)
        self.assertFalse(report.passed)
        self.assertEqual(report.result, "FAIL")
        self.assertEqual(report.highest_severity, RuleSeverity.ERROR)

    def test_finding_above_threshold_fails(self):
        outcomes = [
            _outcome("R1", RuleStatus.VIOLATED, [_finding("R1", RuleSeverity.CRITICAL)]),
        ]
        report = evaluate_gate(outcomes, fail_on=RuleSeverity.ERROR)
        self.assertFalse(report.passed)

    def test_info_finding_passes_error_threshold(self):
        report = evaluate_gate(
            [_outcome("R1", RuleStatus.VIOLATED, [_finding("R1", RuleSeverity.INFO)])],
            fail_on=RuleSeverity.ERROR,
        )
        self.assertTrue(report.passed)

    def test_critical_threshold_only_critical_fails(self):
        info_report = evaluate_gate(
            [_outcome("R1", RuleStatus.VIOLATED, [_finding("R1", RuleSeverity.INFO)])],
            fail_on=RuleSeverity.CRITICAL,
        )
        self.assertTrue(info_report.passed)
        crit_report = evaluate_gate(
            [_outcome("R1", RuleStatus.VIOLATED, [_finding("R1", RuleSeverity.CRITICAL)])],
            fail_on=RuleSeverity.CRITICAL,
        )
        self.assertFalse(crit_report.passed)

    def test_skipped_rules_do_not_fail(self):
        outcomes = [
            _outcome("R1", RuleStatus.SKIPPED),
            _outcome("R2", RuleStatus.SKIPPED),
        ]
        report = evaluate_gate(outcomes, fail_on=RuleSeverity.ERROR)
        self.assertTrue(report.passed)
        self.assertEqual(report.skipped_rule_count, 2)
        self.assertEqual(report.evaluated_rule_count, 0)

    def test_errors_are_counted_not_findings(self):
        outcomes = [
            _outcome("R1", RuleStatus.ERROR, detail="boom"),
            _outcome("R2", RuleStatus.VIOLATED, [_finding("R2", RuleSeverity.INFO)]),
        ]
        report = evaluate_gate(outcomes, fail_on=RuleSeverity.ERROR)
        self.assertTrue(report.passed)  # info below threshold
        self.assertEqual(report.error_rule_count, 1)
        self.assertEqual(report.evaluated_rule_count, 2)

    def test_no_findings_highest_severity_none(self):
        report = evaluate_gate([], fail_on=RuleSeverity.ERROR)
        self.assertTrue(report.passed)
        self.assertIsNone(report.highest_severity)
        self.assertEqual(report.finding_count, 0)

    def test_default_threshold_is_error(self):
        report = evaluate_gate(
            [_outcome("R1", RuleStatus.VIOLATED, [_finding("R1", RuleSeverity.WARNING)])]
        )
        self.assertTrue(report.passed)
        self.assertEqual(report.threshold, RuleSeverity.ERROR)

    def test_highest_severity_among_all_findings(self):
        report = evaluate_gate(
            [
                _outcome("R1", RuleStatus.VIOLATED, [_finding("R1", RuleSeverity.INFO)]),
                _outcome("R2", RuleStatus.VIOLATED, [_finding("R2", RuleSeverity.ERROR)]),
            ],
            fail_on=RuleSeverity.CRITICAL,
        )
        self.assertTrue(report.passed)  # error < critical
        self.assertEqual(report.highest_severity, RuleSeverity.ERROR)


if __name__ == "__main__":
    unittest.main()
