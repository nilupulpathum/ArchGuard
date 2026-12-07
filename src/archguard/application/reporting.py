"""Canonical machine-readable report serialization (JSON contract v1).

Every adapter — the CLI today, the MCP server later — builds its JSON payload
here. Keeping one serializer prevents the engine, the adapters, and the skill
from drifting apart. The contract is documented in ``docs/JSON-CONTRACT.md``.

Only the values of a completed report are serialized; this module never reads
the filesystem and never evaluates a rule.
"""

from __future__ import annotations

import hashlib
import json
from typing import TYPE_CHECKING, Any

from .. import __version__
from ..domain.findings import finding_to_dict
from ..domain.rules import Policy, rule_to_dict

if TYPE_CHECKING:  # pragma: no cover - typing only
    from .analyze import AnalysisReport
    from .check import CheckReport

SCHEMA_VERSION = 1
ENGINE_NAME = "archguard"
UNKNOWN_LANGUAGE = "unknown"


def canonical_json(payload: Any) -> str:
    """Return the canonical, machine-independent JSON encoding of ``payload``.

    Sorted keys and compact separators make the output stable across Python
    versions and platforms, which is what hashing and golden comparisons need.
    """
    return json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def engine_block() -> dict[str, Any]:
    return {"name": ENGINE_NAME, "version": __version__}


def _config_payload(config: Any, policy: Policy) -> dict[str, Any]:
    """Return the content-only config/policy shape used for hashing.

    The absolute repository root, config file path, and timestamps are
    deliberately absent so the fingerprint is machine-independent.
    """
    return {
        "project_name": config.project_name,
        "exclude": list(config.exclude_paths),
        "policy_name": config.policy_name,
        "rules_dir": config.rules_dir,
        "layers": [
            {"name": name, "prefixes": list(prefixes)}
            for name, prefixes in config.layers
        ],
        "policy": {
            "name": policy.name,
            "version": policy.version,
            "rules": [rule_to_dict(rule) for rule in policy.rules],
        },
    }


def config_fingerprint(config: Any, policy: Policy) -> str:
    """Return ``sha256:<hex>`` over the effective config and policy rules."""
    material = canonical_json(_config_payload(config, policy)).encode("utf-8")
    return f"sha256:{hashlib.sha256(material).hexdigest()}"


def coverage_for(report: CheckReport) -> dict[str, Any]:
    """Summarize what was actually analyzed, grouped by module language."""
    repository_languages = {
        language: count
        for language, count in report.repository.languages().items()
        if language != UNKNOWN_LANGUAGE
    }

    modules_by_language: dict[str, list[Any]] = {}
    for module in report.code_model.modules.values():
        modules_by_language.setdefault(module.language, []).append(module)

    capabilities = getattr(report, "capabilities", None) or {}
    languages: dict[str, dict[str, Any]] = {}
    not_analyzed: dict[str, int] = {}

    for language in sorted(set(repository_languages) | set(modules_by_language)):
        modules = modules_by_language.get(language, [])
        edges = [edge for module in modules for edge in module.imports]
        resolved = sum(1 for edge in edges if edge.resolved is not None)
        capability = capabilities.get(language) or {}
        # With no capability registry (for example a hand-built test report),
        # infer availability from whether any module was extracted.
        analyzed = (
            bool(capability.get("available", False))
            if capability
            else bool(modules)
        )
        tier = capability.get("tier") if capability else (1 if modules else None)
        languages[language] = {
            "files": repository_languages.get(language, 0),
            "modules": len(modules),
            "edges": len(edges),
            "resolved": resolved,
            "unresolved": len(edges) - resolved,
            "tier": tier,
        }
        if repository_languages.get(language, 0) and not analyzed:
            not_analyzed[language] = repository_languages[language]

    total_edges = sum(item["edges"] for item in languages.values())
    resolved_edges = sum(item["resolved"] for item in languages.values())
    return {
        "complete": not not_analyzed and not report.extraction_warnings,
        "topology_configured": bool(report.config.layers),
        "files_outside_layers": report.files_outside_layers,
        "resolution_rate": (
            round(resolved_edges / total_edges, 3) if total_edges else None
        ),
        "languages": languages,
        "not_analyzed": not_analyzed,
        "extraction_warnings": [
            {"path": warning.path, "reason": warning.reason}
            for warning in report.extraction_warnings
        ],
    }


def _gate_block(report: CheckReport) -> dict[str, Any]:
    gate = report.gate
    return {
        "result": gate.result,
        "threshold": gate.threshold.value,
        "highest_severity": (
            gate.highest_severity.value
            if gate.highest_severity is not None
            else None
        ),
        "evaluated_rule_count": gate.evaluated_rule_count,
        "skipped_rule_count": gate.skipped_rule_count,
        "error_rule_count": gate.error_rule_count,
        "finding_count": gate.finding_count,
    }


def exit_code_for(report: CheckReport) -> int:
    """Map a completed check report to the exit-code contract.

    0 = pass, 1 = policy failure, 3 = internal/evaluator failure. Usage and
    config failures (2) happen before a report exists and are handled by the
    caller. A tool failure takes precedence over a policy failure.
    """
    if report.gate.error_rule_count > 0:
        return 3
    if report.gate.result == "FAIL":
        return 1
    return 0


def check_report_to_dict(
    report: CheckReport,
    *,
    compact: bool = False,
    max_findings: int | None = None,
    config_source: str | None = None,
) -> dict[str, Any]:
    """Serialize a :class:`CheckReport` as contract v1.

    ``compact=True`` omits the module path list and the directory list, which
    are the two unbounded fields. Findings and outcomes are always kept.
    ``max_findings`` bounds the flattened finding list and sets ``truncated``.
    """
    repository = report.repository.summary()
    model_summary = report.code_model.summary()
    code_model = {
        key: model_summary[key]
        for key in (
            "module_count",
            "import_edge_count",
            "resolved_edge_count",
            "unresolved_edge_count",
            "modules",
        )
    }
    if compact:
        repository = {
            key: value
            for key, value in repository.items()
            if key != "directories"
        }
        code_model = {
            key: value for key, value in code_model.items() if key != "modules"
        }

    findings = [
        finding
        for outcome in report.outcomes
        for finding in outcome.findings
    ]
    findings.sort(
        key=lambda finding: (
            finding.location.path,
            finding.location.line or 0,
            finding.rule_id,
        )
    )
    truncated = False
    if max_findings is not None and len(findings) > max_findings:
        findings = findings[:max_findings]
        truncated = True

    return {
        "schema_version": SCHEMA_VERSION,
        "engine": engine_block(),
        "project": report.project,
        "config": {
            "source": config_source,
            "hash": config_fingerprint(report.config, report.policy),
            "project_name": report.config.project_name,
            "topology_configured": bool(report.config.layers),
            "layers": [
                {"name": name, "prefixes": list(prefixes)}
                for name, prefixes in report.config.layers
            ],
            "exclude": list(report.config.exclude_paths),
        },
        "policy": report.policy.summary(),
        "repository": repository,
        "code_model": code_model,
        "coverage": coverage_for(report),
        "stats": report.stats,
        "gate": _gate_block(report),
        "exit_code": exit_code_for(report),
        "findings": [finding_to_dict(finding) for finding in findings],
        "outcomes": [
            {
                "rule_id": outcome.rule.id,
                "status": outcome.status,
                "detail": outcome.detail,
                "finding_count": outcome.finding_count,
            }
            for outcome in report.outcomes
        ],
        "truncated": truncated,
    }


def analysis_report_to_dict(
    report: AnalysisReport, *, policy_source: str
) -> dict[str, Any]:
    """Serialize an :class:`AnalysisReport` with contract provenance."""
    return {
        "schema_version": SCHEMA_VERSION,
        "engine": engine_block(),
        **report.summary(),
        "policy_source": policy_source,
    }


def rules_to_dict(policy: Policy, source: str) -> dict[str, Any]:
    """Serialize a policy and its rules with contract provenance."""
    return {
        "schema_version": SCHEMA_VERSION,
        "engine": engine_block(),
        "source": source,
        "policy": policy.summary(),
        "rules": [rule_to_dict(rule) for rule in policy.rules],
    }


def explain_result_to_dict(
    result: Any, *, project: str | None = None
) -> dict[str, Any]:
    """Serialize an ``ExplainResult`` with contract provenance.

    The parameter is typed ``Any`` so the serializer never imports the explain
    use case; that would create a module cycle with ``explain`` importing
    ``coverage_for``.
    """
    return {
        "schema_version": SCHEMA_VERSION,
        "engine": engine_block(),
        "project": project,
        "rule_id": result.rule_id,
        "found": result.found,
        "match_count": result.match_count,
        "matches": list(result.matches),
        "available": list(result.available),
        "coverage": result.coverage,
        "truncated": result.truncated,
    }
