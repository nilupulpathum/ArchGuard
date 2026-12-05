"""Policy gate: pure evaluation of rule outcomes against a severity threshold.

The gate decides PASS/FAIL from evaluated findings only. Skipped rules never
fail the gate. Rule errors are not policy findings; they are counted and
reflected in the overall tool result / exit code by the application layer.
"""

from __future__ import annotations

from dataclasses import dataclass

from .findings import RuleStatus, severity_rank
from .rules import RuleSeverity


@dataclass(frozen=True)
class GateReport:
    """Result of evaluating the policy gate."""

    result: str  # "PASS" or "FAIL"
    threshold: RuleSeverity
    highest_severity: RuleSeverity | None
    evaluated_rule_count: int
    skipped_rule_count: int
    error_rule_count: int
    finding_count: int

    @property
    def passed(self) -> bool:
        return self.result == "PASS"


def evaluate_gate(outcomes, fail_on: RuleSeverity = RuleSeverity.ERROR) -> GateReport:
    """Evaluate the policy gate over a collection of :class:`RuleOutcome`.

    A finding fails the gate when its severity is equal to or higher than
    ``fail_on``. Skipped rules do not contribute findings and never fail the
    gate. Rule errors are counted separately and do not become findings.
    """
    threshold_rank = severity_rank(fail_on)
    finding_count = 0
    highest: RuleSeverity | None = None
    evaluated = 0
    skipped = 0
    errors = 0

    for outcome in outcomes:
        if outcome.status == RuleStatus.SKIPPED:
            skipped += 1
            continue
        evaluated += 1
        if outcome.status == RuleStatus.ERROR:
            errors += 1
            continue
        for finding in outcome.findings:
            finding_count += 1
            rank = severity_rank(finding.severity)
            if highest is None or rank > severity_rank(highest):
                highest = finding.severity

    failed = (
        finding_count > 0
        and highest is not None
        and severity_rank(highest) >= threshold_rank
    )
    return GateReport(
        result="FAIL" if failed else "PASS",
        threshold=fail_on,
        highest_severity=highest,
        evaluated_rule_count=evaluated,
        skipped_rule_count=skipped,
        error_rule_count=errors,
        finding_count=finding_count,
    )
