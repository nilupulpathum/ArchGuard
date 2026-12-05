"""Tests for the rule/policy domain model."""

import unittest

from archguard.domain.rules import (
    ArchitectureRule,
    EvaluationMode,
    Policy,
    RuleCategory,
    RuleDefinitionError,
    RuleSeverity,
    rule_from_dict,
    rule_to_dict,
)


def _valid_rule_dict(**overrides):
    data = {
        "id": "ARCH-001",
        "title": "Layering",
        "description": "Dependencies flow inward.",
        "category": "architecture",
    }
    data.update(overrides)
    return data


class RuleFromDictTests(unittest.TestCase):
    def test_minimal_valid_rule_gets_defaults(self):
        rule = rule_from_dict(_valid_rule_dict())
        self.assertEqual(rule.severity, RuleSeverity.WARNING)
        self.assertEqual(rule.evaluation, EvaluationMode.DETERMINISTIC)
        self.assertTrue(rule.enabled)

    def test_all_fields_parsed(self):
        rule = rule_from_dict(
            _valid_rule_dict(
                severity="error",
                evaluation="llm-assisted",
                category="security",
                enabled=False,
            )
        )
        self.assertEqual(rule.severity, RuleSeverity.ERROR)
        self.assertEqual(rule.evaluation, EvaluationMode.LLM_ASSISTED)
        self.assertEqual(rule.category, RuleCategory.SECURITY)
        self.assertFalse(rule.enabled)

    def test_missing_category_rejected(self):
        data = _valid_rule_dict()
        del data["category"]
        with self.assertRaises(RuleDefinitionError):
            rule_from_dict(data)

    def test_unknown_category_rejected(self):
        with self.assertRaises(RuleDefinitionError):
            rule_from_dict(_valid_rule_dict(category="vibes"))

    def test_unknown_severity_rejected(self):
        with self.assertRaises(RuleDefinitionError):
            rule_from_dict(_valid_rule_dict(severity="fatal"))

    def test_unknown_evaluation_rejected(self):
        with self.assertRaises(RuleDefinitionError):
            rule_from_dict(_valid_rule_dict(evaluation="telepathy"))

    def test_non_boolean_enabled_rejected(self):
        with self.assertRaises(RuleDefinitionError):
            rule_from_dict(_valid_rule_dict(enabled="yes"))

    def test_empty_id_rejected(self):
        with self.assertRaises(RuleDefinitionError):
            rule_from_dict(_valid_rule_dict(id="  "))

    def test_non_mapping_rejected(self):
        with self.assertRaises(RuleDefinitionError):
            rule_from_dict(["not", "a", "mapping"])


class RuleRoundTripTests(unittest.TestCase):
    def test_to_dict_round_trips(self):
        rule = rule_from_dict(_valid_rule_dict(severity="error"))
        self.assertEqual(rule_from_dict(rule_to_dict(rule)), rule)


class PolicyTests(unittest.TestCase):
    def test_duplicate_ids_rejected(self):
        rules = [rule_from_dict(_valid_rule_dict()), rule_from_dict(_valid_rule_dict())]
        with self.assertRaises(RuleDefinitionError):
            Policy(name="dup", rules=rules)

    def test_enabled_rules_filters_disabled(self):
        rules = [
            rule_from_dict(_valid_rule_dict(id="A")),
            rule_from_dict(_valid_rule_dict(id="B", enabled=False)),
        ]
        policy = Policy(name="p", rules=rules)
        self.assertEqual([r.id for r in policy.enabled_rules], ["A"])

    def test_find_returns_rule_or_none(self):
        policy = Policy(name="p", rules=[rule_from_dict(_valid_rule_dict(id="A"))])
        self.assertEqual(policy.find("A").title, "Layering")
        self.assertIsNone(policy.find("missing"))

    def test_summary_counts(self):
        rules = [
            ArchitectureRule(
                id="A",
                title="t",
                description="d",
                category=RuleCategory.ARCHITECTURE,
                evaluation=EvaluationMode.DETERMINISTIC,
            ),
            ArchitectureRule(
                id="B",
                title="t",
                description="d",
                category=RuleCategory.SECURITY,
                evaluation=EvaluationMode.LLM_ASSISTED,
                enabled=False,
            ),
        ]
        summary = Policy(name="p", rules=rules).summary()
        self.assertEqual(summary["total_rules"], 2)
        self.assertEqual(summary["enabled_rules"], 1)
        self.assertEqual(summary["by_category"], {"architecture": 1})


if __name__ == "__main__":
    unittest.main()
