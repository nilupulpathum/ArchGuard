"""Finding and rule-outcome domain models.

Deterministic analysis results: each finding carries a rule id, severity,
location, message, evidence, and recommendation. RuleOutcomes bundle findings
with a status and maintain strict consistency invariants.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .rules import ArchitectureRule, RuleSeverity


@dataclass(frozen=True)
class Location:
    """A file location, optionally with a line number.

    Paths use repository-relative POSIX notation. Line numbers are positive
    when present.
    """

    path: str
    line: int | None = None

    def __post_init__(self) -> None:
        if not self.path or not self.path.strip():
            raise ValueError("location path must be non-empty")
        if self.line is not None and self.line < 1:
            raise ValueError(
                f"line number must be positive when present, got {self.line!r}"
            )

    def formatted(self) -> str:
        """Human-readable ``path[:line]`` representation."""
        return f"{self.path}:{self.line}" if self.line is not None else self.path


@dataclass(frozen=True)
class Finding:
    """A single deterministic analysis finding."""

    rule_id: str
    severity: RuleSeverity
    location: Location
    message: str
    evidence: str
    recommendation: str = ""

    def __post_init__(self) -> None:
        if not self.rule_id or not self.rule_id.strip():
            raise ValueError("rule_id must be a non-empty string")
        if not self.message or not self.message.strip():
            raise ValueError("message must be a non-empty string")
        if not self.evidence or not self.evidence.strip():
            raise ValueError("evidence must be a non-empty string")


class RuleStatus(str):
    """Outcome status of a single rule evaluation."""

    PASSED = "passed"
    VIOLATED = "violated"
    SKIPPED = "skipped"
    ERROR = "error"


@dataclass(frozen=True)
class RuleOutcome:
    """Result of evaluating one architecture rule."""

    rule: ArchitectureRule
    status: RuleStatus
    findings: tuple[Finding, ...] = ()
    detail: str = ""

    def __post_init__(self) -> None:
        findings = tuple(self.findings)
        object.__setattr__(self, "findings", findings)
        rule_id = getattr(self.rule, "id", "?")
        if self.status == RuleStatus.VIOLATED and len(findings) == 0:
            raise ValueError(f"rule {rule_id!r}: violated requires at least one finding")
        if self.status in (
            RuleStatus.PASSED,
            RuleStatus.SKIPPED,
            RuleStatus.ERROR,
        ) and len(findings) > 0:
            raise ValueError(
                f"rule {rule_id!r}: {self.status} requires zero findings"
            )
        if self.status == RuleStatus.ERROR and not self.detail.strip():
            raise ValueError(
                f"rule {rule_id!r}: error requires an explanatory detail"
            )

    @property
    def finding_count(self) -> int:
        return len(self.findings)


def severity_rank(severity: RuleSeverity) -> int:
    """Return the rank of a severity (lowest to highest).

    Ordering: info < warning < error < critical. Centralised here so the gate
    and reports never compare severities with raw operators.
    """
    return _SEVERITY_RANK[severity]


_SEVERITY_RANK: dict[RuleSeverity, int] = {
    RuleSeverity.INFO: 0,
    RuleSeverity.WARNING: 1,
    RuleSeverity.ERROR: 2,
    RuleSeverity.CRITICAL: 3,
}


def finding_to_dict(finding: Finding) -> dict[str, Any]:
    return {
        "rule_id": finding.rule_id,
        "severity": finding.severity.value,
        "location": {
            "path": finding.location.path,
            "line": finding.location.line,
        },
        "message": finding.message,
        "evidence": finding.evidence,
        "recommendation": finding.recommendation,
    }


def rule_outcome_to_dict(outcome: RuleOutcome) -> dict[str, Any]:
    return {
        "rule_id": outcome.rule.id,
        "status": outcome.status.value,
        "detail": outcome.detail,
        "findings": [finding_to_dict(f) for f in outcome.findings],
    }
