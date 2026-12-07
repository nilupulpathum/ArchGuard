"""Application use case: explain a single deterministic finding.

The agent gets context for a finding the engine already reported without
reimplementing analysis. Evidence is limited to paths, lines, import names,
and configured layers; this module never reads source file contents and never
produces a verdict of its own.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ..domain.code_model import ImportEdge
from ..domain.graph import find_cycles
from ..domain.rules import ArchitectureRule
from .check import CheckReport

#: Maximum outgoing or incoming edges returned for one module.
MAX_EDGES = 100
#: Maximum alternative findings returned when nothing matches.
MAX_AVAILABLE = 20


@dataclass(frozen=True)
class ExplainResult:
    """Result of looking one finding up in a completed check report."""

    rule_id: str
    found: bool
    match_count: int
    matches: tuple[dict[str, Any], ...] = ()
    available: tuple[dict[str, Any], ...] = ()
    coverage: dict[str, Any] = field(default_factory=dict)
    truncated: bool = False


def normalize_path(path: str) -> str:
    """Normalize a caller-supplied repository-relative path."""
    cleaned = path.replace("\\", "/").strip()
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    return cleaned


def explain_finding(
    report: CheckReport,
    rule_id: str,
    path: str,
    line: int | None = None,
) -> ExplainResult:
    """Explain the findings for ``rule_id`` at ``path`` (optionally ``line``).

    All matches are returned with ``match_count``. When nothing matches,
    ``found`` is false and a bounded list of available ``(rule_id, path,
    line)`` tuples is returned so the caller can correct itself.
    """
    wanted_rule = rule_id.strip().upper()
    wanted_path = normalize_path(path)
    outcome = next(
        (o for o in report.outcomes if o.rule.id.upper() == wanted_rule), None
    )

    occurrences = tuple(
        finding
        for outcome_item in report.outcomes
        if outcome_item.rule.id.upper() == wanted_rule
        for finding in outcome_item.findings
        if normalize_path(finding.location.path) == wanted_path
        and (line is None or finding.location.line == line)
    )

    if not occurrences:
        return ExplainResult(
            rule_id=wanted_rule,
            found=False,
            match_count=0,
            available=_available(report),
            coverage=_coverage(report),
        )

    cycles = _cycles_for(report, wanted_path) if wanted_rule == "ARCH-002" else ()
    matches = tuple(
        _match_payload(report, outcome.rule, finding, cycles)
        for finding in occurrences
    )
    return ExplainResult(
        rule_id=wanted_rule,
        found=True,
        match_count=len(matches),
        matches=matches,
        coverage=_coverage(report),
    )


def _coverage(report: CheckReport) -> dict[str, Any]:
    # Imported lazily to keep this module free of a hard dependency on the
    # serializer when only the in-memory result is needed.
    from .reporting import coverage_for

    return coverage_for(report)


def _available(report: CheckReport) -> tuple[dict[str, Any], ...]:
    entries: list[dict[str, Any]] = []
    for outcome in report.outcomes:
        for finding in outcome.findings:
            entries.append(
                {
                    "rule_id": finding.rule_id,
                    "path": normalize_path(finding.location.path),
                    "line": finding.location.line,
                }
            )
    entries.sort(key=lambda item: (item["rule_id"], item["path"], item["line"] or 0))
    return tuple(entries[:MAX_AVAILABLE])


def _cycles_for(report: CheckReport, path: str) -> tuple[list[str], ...]:
    cycles = find_cycles(report.code_model.resolved_edges())
    return tuple(cycle for cycle in cycles if path in cycle)


def _match_payload(
    report: CheckReport,
    rule: ArchitectureRule,
    finding: Any,
    cycles: tuple[list[str], ...],
) -> dict[str, Any]:
    module = report.code_model.module(finding.location.path)
    outgoing = _bounded(
        report.code_model.imports_for(finding.location.path), report
    )
    incoming = _bounded(
        tuple(
            edge
            for edge in report.code_model.resolved_edges()
            if edge.resolved == finding.location.path
        ),
        report,
    )
    cycle = next(
        (c for c in cycles if c and c[0] == finding.location.path),
        cycles[0] if cycles else None,
    )
    return {
        "finding": {
            "rule_id": finding.rule_id,
            "severity": finding.severity.value,
            "location": {
                "path": normalize_path(finding.location.path),
                "line": finding.location.line,
            },
            "message": finding.message,
            "evidence": finding.evidence,
            "recommendation": finding.recommendation,
        },
        "rule": {
            "id": rule.id,
            "title": rule.title,
            "category": rule.category.value,
            "severity": rule.severity.value,
            "evaluation": rule.evaluation.value,
        },
        "module": (
            {
                "path": module.path,
                "language": module.language,
                "import_count": len(module.imports),
            }
            if module is not None
            else None
        ),
        "outgoing_edges": list(outgoing),
        "incoming_edges": list(incoming),
        "cycle": cycle,
        "coverage": _coverage(report),
    }


def _bounded(
    edges: tuple[ImportEdge, ...], report: CheckReport
) -> tuple[dict[str, Any], ...]:
    rows: list[dict[str, Any]] = []
    for edge in edges[:MAX_EDGES]:
        rows.append(
            {
                "importer": edge.importer,
                "importer_layer": report.config.layer_for_path(edge.importer),
                "target": edge.target,
                "resolved": edge.resolved,
                "target_layer": (
                    report.config.layer_for_path(edge.resolved)
                    if edge.resolved is not None
                    else None
                ),
                "line": edge.line,
            }
        )
    return tuple(rows)
