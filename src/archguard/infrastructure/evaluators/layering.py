"""ARCH-001: layered dependencies flow inward.

Evaluates resolved internal import dependencies against the configured
architecture layer topology. A violation occurs when a dependency points
outward (from an inner layer to an outer layer).
"""

from __future__ import annotations

from ...domain.code_model import CodeModel
from ...domain.findings import (
    Finding,
    Location,
    RuleOutcome,
    RuleStatus,
)
from ...domain.rules import ArchitectureRule
from ...config import ArchguardConfig

RULE_ID = "ARCH-001"


def evaluate_layering(
    rule: ArchitectureRule,
    model: CodeModel,
    config: ArchguardConfig | None = None,
) -> RuleOutcome:
    """Evaluate ARCH-001 against the configured layer topology."""
    config = config or ArchguardConfig()

    if not config.layers:
        return RuleOutcome(
            rule=rule,
            status=RuleStatus.SKIPPED,
            detail="No architecture layer topology configured.",
        )

    layer_names = config.layer_names()
    findings: list[Finding] = []
    unlayered = 0

    for edge in model.resolved_edges():
        importer_layer = config.layer_for_path(edge.importer)
        target_layer = config.layer_for_path(edge.resolved or "")
        if importer_layer is None or target_layer is None:
            unlayered += 1
            continue
        importer_idx = layer_names.index(importer_layer)
        target_idx = layer_names.index(target_layer)
        # Order is outermost -> innermost. Outer -> inner is allowed;
        # inner -> outer (importer_idx > target_idx) is a violation.
        if importer_idx > target_idx:
            findings.append(
                Finding(
                    rule_id=rule.id,
                    severity=rule.severity,
                    location=Location(path=edge.importer, line=edge.line),
                    message=(
                        f"{importer_layer} layer depends on the "
                        f"{target_layer} layer."
                    ),
                    evidence=f"{edge.importer} imports {edge.target}.",
                    recommendation=(
                        "Move the dependency behind an application-layer "
                        "abstraction."
                    ),
                )
            )

    findings.sort(
        key=lambda f: (f.location.path, f.location.line or 0, f.rule_id)
    )
    detail = ""
    if unlayered:
        detail = f"{unlayered} unlayered dependency(ies) not evaluated."

    if findings:
        return RuleOutcome(
            rule=rule,
            status=RuleStatus.VIOLATED,
            findings=tuple(findings),
            detail=detail,
        )
    return RuleOutcome(
        rule=rule,
        status=RuleStatus.PASSED,
        detail=detail,
    )
