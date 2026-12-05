"""Core domain model for architecture rules and policies.

This module is deliberately dependency-free: rules are plain validated data so
they can be serialized, stored, and reasoned about without any infrastructure.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Mapping


class RuleDefinitionError(ValueError):
    """Raised when a rule or policy definition is structurally invalid."""


class RuleCategory(str, Enum):
    ARCHITECTURE = "architecture"
    SOLID = "solid"
    CLEAN_CODE = "clean_code"
    MIDDLEWARE = "middleware"
    SECURITY = "security"


class RuleSeverity(str, Enum):
    ERROR = "error"
    WARNING = "warning"
    INFO = "info"
    CRITICAL = "critical"


class EvaluationMode(str, Enum):
    """How a rule is evaluated.

    DETERMINISTIC: a static-analysis tool or script decides pass/fail.
    LLM_ASSISTED: deterministic evidence is gathered first, then an LLM
        reasons over it. Never sufficient alone for security-critical checks.
    MANUAL: requires human review; tracked, never auto-decided.
    """

    DETERMINISTIC = "deterministic"
    LLM_ASSISTED = "llm-assisted"
    MANUAL = "manual"


@dataclass(frozen=True)
class ArchitectureRule:
    """A single, machine-readable architecture rule."""

    id: str
    title: str
    description: str
    category: RuleCategory
    severity: RuleSeverity = RuleSeverity.WARNING
    evaluation: EvaluationMode = EvaluationMode.DETERMINISTIC
    enabled: bool = True

    def __post_init__(self) -> None:
        if not self.id or not self.id.strip():
            raise RuleDefinitionError("rule id must be a non-empty string")
        if not self.title.strip():
            raise RuleDefinitionError(f"rule {self.id!r}: title must be non-empty")
        if not self.description.strip():
            raise RuleDefinitionError(
                f"rule {self.id!r}: description must be non-empty"
            )


def rule_from_dict(data: Mapping[str, Any]) -> ArchitectureRule:
    """Build an :class:`ArchitectureRule` from a plain mapping (e.g. TOML)."""
    if not isinstance(data, Mapping):
        raise RuleDefinitionError("rule definition must be a mapping")
    try:
        category = RuleCategory(data["category"])
    except KeyError as exc:
        raise RuleDefinitionError("rule definition is missing 'category'") from exc
    except ValueError as exc:
        raise RuleDefinitionError(
            f"unknown rule category: {data.get('category')!r}"
        ) from exc
    try:
        severity = RuleSeverity(data.get("severity", RuleSeverity.WARNING.value))
    except ValueError as exc:
        raise RuleDefinitionError(
            f"unknown rule severity: {data.get('severity')!r}"
        ) from exc
    try:
        evaluation = EvaluationMode(
            data.get("evaluation", EvaluationMode.DETERMINISTIC.value)
        )
    except ValueError as exc:
        raise RuleDefinitionError(
            f"unknown evaluation mode: {data.get('evaluation')!r}"
        ) from exc
    enabled = data.get("enabled", True)
    if not isinstance(enabled, bool):
        raise RuleDefinitionError(
            f"rule {data.get('id')!r}: 'enabled' must be a boolean"
        )
    for key in ("id", "title", "description"):
        if not isinstance(data.get(key), str):
            raise RuleDefinitionError(f"rule definition is missing {key!r} (string)")
    return ArchitectureRule(
        id=data["id"],
        title=data["title"],
        description=data["description"],
        category=category,
        severity=severity,
        evaluation=evaluation,
        enabled=enabled,
    )


def rule_to_dict(rule: ArchitectureRule) -> dict[str, Any]:
    """Serialize a rule back to plain data (round-trips with rule_from_dict)."""
    return {
        "id": rule.id,
        "title": rule.title,
        "description": rule.description,
        "category": rule.category.value,
        "severity": rule.severity.value,
        "evaluation": rule.evaluation.value,
        "enabled": rule.enabled,
    }


@dataclass
class Policy:
    """A named, versioned set of rules applied to a repository."""

    name: str
    rules: list[ArchitectureRule] = field(default_factory=list)
    version: str = "0.1.0"

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise RuleDefinitionError("policy name must be non-empty")
        seen: set[str] = set()
        for rule in self.rules:
            if rule.id in seen:
                raise RuleDefinitionError(f"duplicate rule id: {rule.id!r}")
            seen.add(rule.id)

    @property
    def enabled_rules(self) -> list[ArchitectureRule]:
        return [rule for rule in self.rules if rule.enabled]

    def find(self, rule_id: str) -> ArchitectureRule | None:
        for rule in self.rules:
            if rule.id == rule_id:
                return rule
        return None

    def summary(self) -> dict[str, Any]:
        by_category: dict[str, int] = {}
        by_evaluation: dict[str, int] = {}
        for rule in self.enabled_rules:
            by_category[rule.category.value] = (
                by_category.get(rule.category.value, 0) + 1
            )
            by_evaluation[rule.evaluation.value] = (
                by_evaluation.get(rule.evaluation.value, 0) + 1
            )
        return {
            "name": self.name,
            "version": self.version,
            "total_rules": len(self.rules),
            "enabled_rules": len(self.enabled_rules),
            "by_category": by_category,
            "by_evaluation": by_evaluation,
        }
