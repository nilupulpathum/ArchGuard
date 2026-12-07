"""Pure tool handlers for the MCP adapter.

Each handler calls the same application use cases as the CLI. There is no rule
logic here: the deterministic engine produces every finding and verdict, and
these functions only shape its output for an agent.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Callable

from archguard.application.analyze import analyze_repository
from archguard.application.check import CheckReport, check_repository
from archguard.application.explain import explain_finding
from archguard.application.reporting import (
    analysis_report_to_dict,
    check_report_to_dict,
    explain_result_to_dict,
    rules_to_dict,
)
from archguard.config import ConfigError, load_effective_config
from archguard.domain.repository import RepositoryModel
from archguard.domain.rules import RuleDefinitionError, RuleSeverity
from archguard.infrastructure.composition import (
    default_evaluators,
    default_extractors,
    default_reader,
)
from archguard.infrastructure.extractors.capabilities import EXTRACTOR_CAPABILITIES
from archguard.infrastructure.policy_loader import load_policy

from .errors import ToolFailure, error_payload
from .policy import Limits, enforce_limits, effective_finding_limit, resolve_root
from .schemas import TOOL_INPUT_SCHEMAS

TOOL_NAMES = tuple(TOOL_INPUT_SCHEMAS)


def _config_source(config_path: Path | None) -> str | None:
    return config_path.name if config_path is not None else None


def _resolve(root: str, extra_roots: tuple[Path, ...] = ()) -> Path:
    return resolve_root(root, extra_roots)


def _limits() -> Limits:
    return Limits.from_env()


def _check(repository: RepositoryModel, limits: Limits) -> None:
    enforce_limits(repository.file_count, repository.total_bytes, limits)


def _parse_fail_on(value: str) -> RuleSeverity:
    try:
        return RuleSeverity(value)
    except ValueError as exc:
        raise ToolFailure(
            "invalid_argument",
            f"unknown fail_on value: {value!r}",
            {"fail_on": value, "allowed": [item.value for item in RuleSeverity]},
        ) from exc


def _inventory(
    root: Path, config: Any, policy: Any
) -> RepositoryModel:
    """Read the repository inventory before extraction, so limits can refuse."""
    report = analyze_repository(
        root, config=config, policy=policy, reader=default_reader(config)
    )
    return report.repository


def _checked_report(
    root: Path,
    *,
    fail_on: RuleSeverity = RuleSeverity.ERROR,
    limits: Limits | None = None,
) -> tuple[CheckReport, Path | None]:
    limits = limits or _limits()
    config, config_path = load_effective_config(root)
    policy, _ = load_policy(config, root)
    _check(_inventory(root, config, policy), limits)
    report = check_repository(
        root,
        config=config,
        policy=policy,
        reader=default_reader(config),
        extractors=default_extractors(root),
        evaluators=default_evaluators(),
        fail_on=fail_on,
        capabilities=EXTRACTOR_CAPABILITIES,
    )
    _check(report.repository, limits)
    return report, config_path


def analyze(root: str, *, extra_roots: tuple[Path, ...] = ()) -> dict[str, Any]:
    """Inventory a repository and report what ArchGuard can analyze."""
    resolved = _resolve(root, extra_roots)
    limits = _limits()
    config, config_path = load_effective_config(resolved)
    policy, source = load_policy(config, resolved)
    report = analyze_repository(
        resolved, config=config, policy=policy, reader=default_reader(config)
    )
    _check(report.repository, limits)
    payload = analysis_report_to_dict(report, policy_source=source)
    payload["config_source"] = _config_source(config_path)
    return {"ok": True, **payload}


def list_rules(root: str, *, extra_roots: tuple[Path, ...] = ()) -> dict[str, Any]:
    """List the rules in the repository's effective policy."""
    resolved = _resolve(root, extra_roots)
    config, _ = load_effective_config(resolved)
    policy, source = load_policy(config, resolved)
    return {"ok": True, **rules_to_dict(policy, source)}


def check(
    root: str,
    fail_on: str = "error",
    max_findings: int | None = None,
    *,
    extra_roots: tuple[Path, ...] = (),
) -> dict[str, Any]:
    """Run the deterministic check and return the compact contract payload."""
    resolved = _resolve(root, extra_roots)
    limits = _limits()
    severity = _parse_fail_on(fail_on)
    finding_limit = effective_finding_limit(max_findings, limits)
    report, config_path = _checked_report(resolved, fail_on=severity, limits=limits)
    payload = check_report_to_dict(
        report,
        compact=True,
        max_findings=finding_limit,
        config_source=_config_source(config_path),
    )
    return {"ok": True, **payload}


def explain(
    root: str,
    rule_id: str,
    path: str,
    line: int | None = None,
    *,
    extra_roots: tuple[Path, ...] = (),
) -> dict[str, Any]:
    """Explain one finding from a completed deterministic check."""
    if not isinstance(rule_id, str) or not rule_id.strip():
        raise ToolFailure(
            "invalid_argument", "rule_id must be a non-empty string", {"rule_id": rule_id}
        )
    if not isinstance(path, str) or not path.strip():
        raise ToolFailure(
            "invalid_argument", "path must be a non-empty string", {"path": path}
        )
    if line is not None and (
        not isinstance(line, int) or isinstance(line, bool) or line < 1
    ):
        raise ToolFailure(
            "invalid_argument", "line must be a positive integer", {"line": line}
        )
    resolved = _resolve(root, extra_roots)
    report, _ = _checked_report(resolved)
    result = explain_finding(report, rule_id, path, line)
    return {"ok": True, **explain_result_to_dict(result, project=report.project)}


_HANDLERS: dict[str, Callable[..., dict[str, Any]]] = {
    "analyze_repository": analyze,
    "list_rules": list_rules,
    "check_repository": check,
    "explain_finding": explain,
}


def _validate_arguments(name: str, arguments: Any) -> dict[str, Any]:
    schema = TOOL_INPUT_SCHEMAS[name]
    if not isinstance(arguments, dict):
        raise ToolFailure(
            "invalid_argument", "tool arguments must be an object", {"tool": name}
        )
    allowed = set(schema["properties"])
    unknown = sorted(set(arguments) - allowed)
    if unknown:
        raise ToolFailure(
            "invalid_argument",
            f"unknown arguments for {name}: {', '.join(unknown)}",
            {"tool": name, "unknown": unknown, "allowed": sorted(allowed)},
        )
    missing = sorted(set(schema["required"]) - set(arguments))
    if missing:
        raise ToolFailure(
            "invalid_argument",
            f"missing required arguments for {name}: {', '.join(missing)}",
            {"tool": name, "missing": missing},
        )
    return arguments


def call_tool(
    name: str, arguments: Any, *, extra_roots: tuple[Path, ...] = ()
) -> dict[str, Any]:
    """Dispatch a tool call and convert every failure into a payload.

    A completed check always returns ``ok: true``, including exit codes 1 and 3;
    only usage, config, path, and size failures return ``ok: false``.
    """
    handler = _HANDLERS.get(name)
    if handler is None:
        return error_payload(
            "invalid_argument",
            f"unknown tool: {name}",
            {"tool": name, "allowed": sorted(_HANDLERS)},
        )
    try:
        return handler(**_validate_arguments(name, arguments), extra_roots=extra_roots)
    except ToolFailure as exc:
        return exc.to_payload()
    except ConfigError as exc:
        return error_payload("config_invalid", str(exc))
    except RuleDefinitionError as exc:
        return error_payload("rule_definition_invalid", str(exc))
    except TypeError as exc:
        return error_payload("invalid_argument", str(exc), {"tool": name})
    except Exception as exc:  # noqa: BLE001 - tool boundary
        print(f"archguard-mcp: internal error in {name}: {exc}", file=sys.stderr)
        return error_payload("internal", f"internal error in {name}: {exc}")
