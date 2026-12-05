"""Built-in default policy.

These rules document the *kinds* of checks ArchGuard will enforce. Each rule
declares its intended :class:`EvaluationMode` so the deterministic-vs-LLM split
is visible from the start. Security rules are deterministic by design.

The built-in policy is pure domain data: it contains no filesystem or parser
access, so it may be used as an application default without violating the
dependency rule.
"""

from __future__ import annotations

from .rules import (
    ArchitectureRule,
    EvaluationMode,
    Policy,
    RuleCategory,
    RuleSeverity,
)

BUILTIN_RULES: list[ArchitectureRule] = [
    ArchitectureRule(
        id="ARCH-001",
        title="Layered dependencies flow inward",
        description=(
            "Higher-level layers (e.g. UI, API) may depend on inner layers "
            "(e.g. domain), never the reverse."
        ),
        category=RuleCategory.ARCHITECTURE,
        severity=RuleSeverity.ERROR,
        evaluation=EvaluationMode.DETERMINISTIC,
    ),
    ArchitectureRule(
        id="ARCH-002",
        title="No circular module dependencies",
        description=(
            "Modules must not form circular import dependencies (e.g. "
            "A -> B -> A). Self-imports and longer cycles are also detected."
        ),
        category=RuleCategory.ARCHITECTURE,
        severity=RuleSeverity.ERROR,
        evaluation=EvaluationMode.DETERMINISTIC,
    ),
    ArchitectureRule(
        id="SEC-001",
        title="No hardcoded secrets",
        description=(
            "Source files must not contain hardcoded passwords, API keys, or "
            "tokens. Security-critical: evaluated deterministically, never by "
            "LLM alone."
        ),
        category=RuleCategory.SECURITY,
        severity=RuleSeverity.ERROR,
        evaluation=EvaluationMode.DETERMINISTIC,
    ),
    ArchitectureRule(
        id="SOLID-001",
        title="Single responsibility",
        description=(
            "Modules and classes should have one reason to change. Oversized "
            "'god objects' are flagged from deterministic size/dependency "
            "evidence with LLM-assisted judgment."
        ),
        category=RuleCategory.SOLID,
        severity=RuleSeverity.WARNING,
        evaluation=EvaluationMode.LLM_ASSISTED,
    ),
    ArchitectureRule(
        id="CLEAN-001",
        title="Meaningful names",
        description=(
            "Identifiers should reveal intent. Requires semantic judgment, "
            "so evaluation is LLM-assisted over deterministic occurrences."
        ),
        category=RuleCategory.CLEAN_CODE,
        severity=RuleSeverity.INFO,
        evaluation=EvaluationMode.LLM_ASSISTED,
    ),
    ArchitectureRule(
        id="MID-001",
        title="Middleware ordering is valid",
        description=(
            "Middleware that downstream components depend on (e.g. "
            "authentication before authorization) must be registered in a "
            "valid order."
        ),
        category=RuleCategory.MIDDLEWARE,
        severity=RuleSeverity.ERROR,
        evaluation=EvaluationMode.DETERMINISTIC,
    ),
]


def builtin_policy() -> Policy:
    """Return the default policy containing all built-in rules."""
    return Policy(name="default", version="0.1.0", rules=list(BUILTIN_RULES))
