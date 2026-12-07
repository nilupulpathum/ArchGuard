"""ARCH-002: circular module dependencies.

Produces one finding per cycle with the complete dependency chain in the
evidence. Cycle detection itself is a pure domain function
(``domain.graph.find_cycles``) so the explain use case can reuse it without
importing an adapter.
"""

from __future__ import annotations

from ...domain.code_model import CodeModel
from ...domain.findings import (
    Finding,
    Location,
    RuleOutcome,
    RuleStatus,
)
from ...domain.graph import find_cycles
from ...domain.rules import ArchitectureRule

RULE_ID = "ARCH-002"


def evaluate_cycles(
    rule: ArchitectureRule,
    model: CodeModel,
    config=None,
) -> RuleOutcome:
    """Evaluate ARCH-002 against the resolved import graph."""
    edges = model.resolved_edges()
    cycles = find_cycles(edges)

    findings: list[Finding] = []
    for cycle in cycles:
        chain = " -> ".join(cycle)
        findings.append(
            Finding(
                rule_id=rule.id,
                severity=rule.severity,
                location=Location(path=cycle[0], line=None),
                message=f"Circular dependency: {chain}.",
                evidence=chain,
                recommendation=(
                    "Refactor to break the dependency cycle, for example by "
                    "introducing an abstraction or inverting the dependency."
                ),
            )
        )

    findings.sort(key=lambda f: (f.location.path, f.message))
    if findings:
        return RuleOutcome(
            rule=rule,
            status=RuleStatus.VIOLATED,
            findings=tuple(findings),
        )
    return RuleOutcome(rule=rule, status=RuleStatus.PASSED)
