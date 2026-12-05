"""Tests for the Finding, Location, RuleStatus, and RuleOutcome domain models."""

import unittest

from archguard.domain.findings import (
    Finding,
    Location,
    RuleOutcome,
    RuleStatus,
    severity_rank,
)
from archguard.domain.rules import RuleSeverity


class LocationTests(unittest.TestCase):
    def test_valid_location(self):
        loc = Location(path="src/domain/order.py", line=3)
        self.assertEqual(loc.path, "src/domain/order.py")
        self.assertEqual(loc.line, 3)
        self.assertEqual(loc.formatted(), "src/domain/order.py:3")

    def test_location_without_line(self):
        loc = Location(path="README.md")
        self.assertIsNone(loc.line)
        self.assertEqual(loc.formatted(), "README.md")

    def test_empty_path_rejected(self):
        with self.assertRaises(ValueError):
            Location(path="")

    def test_negative_line_rejected(self):
        with self.assertRaises(ValueError):
            Location(path="src/x.py", line=0)
        with self.assertRaises(ValueError):
            Location(path="src/x.py", line=-1)


class FindingTests(unittest.TestCase):
    def _valid(self, **overrides):
        data = dict(
            rule_id="ARCH-001",
            severity=RuleSeverity.ERROR,
            location=Location(path="src/domain/order.py", line=3),
            message="Domain layer depends on the UI layer.",
            evidence="src/domain/order.py imports ui.views.",
            recommendation="Move the dependency behind an application-layer abstraction.",
        )
        data.update(overrides)
        return Finding(**data)

    def test_valid_finding(self):
        finding = self._valid()
        self.assertEqual(finding.rule_id, "ARCH-001")
        self.assertEqual(finding.severity, RuleSeverity.ERROR)
        self.assertTrue(finding.recommendation)

    def test_recommendation_may_be_empty(self):
        finding = self._valid(recommendation="")
        self.assertEqual(finding.recommendation, "")

    def test_empty_rule_id_rejected(self):
        with self.assertRaises(ValueError):
            self._valid(rule_id="")

    def test_empty_message_rejected(self):
        with self.assertRaises(ValueError):
            self._valid(message="")

    def test_empty_evidence_rejected(self):
        with self.assertRaises(ValueError):
            self._valid(evidence="")


class RuleOutcomeTests(unittest.TestCase):
    def _rule(self, rule_id="ARCH-001"):
        from archguard.domain.rules import ArchitectureRule, RuleCategory

        return ArchitectureRule(
            id=rule_id,
            title="t",
            description="d",
            category=RuleCategory.ARCHITECTURE,
        )

    def test_violated_requires_finding(self):
        with self.assertRaises(ValueError):
            RuleOutcome(rule=self._rule(), status=RuleStatus.VIOLATED)

    def test_passed_forbids_findings(self):
        with self.assertRaises(ValueError):
            RuleOutcome(
                rule=self._rule(),
                status=RuleStatus.PASSED,
                findings=(Finding(rule_id="x", severity=RuleSeverity.INFO, location=Location(path="a"), message="m", evidence="e"),),
            )

    def test_skipped_forbids_findings(self):
        with self.assertRaises(ValueError):
            RuleOutcome(
                rule=self._rule(),
                status=RuleStatus.SKIPPED,
                findings=(Finding(rule_id="x", severity=RuleSeverity.INFO, location=Location(path="a"), message="m", evidence="e"),),
            )

    def test_error_requires_detail(self):
        with self.assertRaises(ValueError):
            RuleOutcome(rule=self._rule(), status=RuleStatus.ERROR)

    def test_error_with_detail_and_no_findings_ok(self):
        outcome = RuleOutcome(
            rule=self._rule(),
            status=RuleStatus.ERROR,
            detail="evaluator raised",
        )
        self.assertEqual(outcome.finding_count, 0)

    def test_violated_with_findings_ok(self):
        finding = Finding(
            rule_id="ARCH-001",
            severity=RuleSeverity.ERROR,
            location=Location(path="a", line=1),
            message="m",
            evidence="e",
        )
        outcome = RuleOutcome(
            rule=self._rule(),
            status=RuleStatus.VIOLATED,
            findings=(finding,),
        )
        self.assertEqual(outcome.finding_count, 1)


class SeverityRankTests(unittest.TestCase):
    def test_ordering(self):
        self.assertLess(
            severity_rank(RuleSeverity.INFO),
            severity_rank(RuleSeverity.WARNING),
        )
        self.assertLess(
            severity_rank(RuleSeverity.WARNING),
            severity_rank(RuleSeverity.ERROR),
        )
        self.assertLess(
            severity_rank(RuleSeverity.ERROR),
            severity_rank(RuleSeverity.CRITICAL),
        )


if __name__ == "__main__":
    unittest.main()
