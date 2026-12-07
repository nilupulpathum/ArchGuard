"""Command-line interface.

* ``archguard analyze <repository>`` — deterministic repository inventory.
* ``archguard check <repository>`` — deterministic architecture check
  (Milestone 2): rule evaluation, policy gate, and exit codes.
* ``archguard rules`` — list the rules in the active policy.
* ``archguard explain <repository>`` — explain one finding with its import
  edges, layer placement, and cycle context. ``found`` is the signal, not the
  exit code.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .application.analyze import analyze_repository
from .application.check import check_repository
from .application.explain import explain_finding
from .application.reporting import (
    analysis_report_to_dict,
    check_report_to_dict,
    exit_code_for,
    explain_result_to_dict,
    rules_to_dict,
)
from .config import (
    CONFIG_FILENAME,
    ArchguardConfig,
    ConfigError,
    find_config,
    load_config,
    load_effective_config,
)
from .domain.findings import RuleStatus
from .domain.rules import Policy, RuleDefinitionError, RuleSeverity
from .infrastructure.composition import (
    default_evaluators,
    default_extractors,
    default_reader,
)
from .infrastructure.extractors.capabilities import EXTRACTOR_CAPABILITIES
from .infrastructure.policy_loader import load_policy


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="archguard",
        description="Understand and enforce software architecture.",
    )
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {__version__}"
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    analyze = subparsers.add_parser(
        "analyze", help="Inventory a repository (files, languages, policy)."
    )
    analyze.add_argument("repository", help="Path to the repository to analyze.")
    analyze.add_argument(
        "--config",
        default=None,
        help=f"Explicit config file (default: search for {CONFIG_FILENAME}).",
    )
    analyze.add_argument(
        "--format", choices=("text", "json"), default="text", help="Output format."
    )

    check = subparsers.add_parser(
        "check", help="Check a repository against its architecture policy."
    )
    check.add_argument("repository", help="Path to the repository to check.")
    check.add_argument(
        "--config",
        default=None,
        help=f"Explicit config file (default: search for {CONFIG_FILENAME}).",
    )
    check.add_argument(
        "--format", choices=("text", "json"), default="text", help="Output format."
    )
    check.add_argument(
        "--fail-on",
        choices=[s.value for s in RuleSeverity],
        default=RuleSeverity.ERROR.value,
        help="Fail the gate when a finding reaches this severity (default: error).",
    )

    rules = subparsers.add_parser("rules", help="List the rules in a policy.")
    rules.add_argument(
        "--rules-dir",
        default=None,
        help="Directory of *.toml rule files (default: built-in policy).",
    )
    rules.add_argument(
        "--format", choices=("text", "json"), default="text", help="Output format."
    )

    explain = subparsers.add_parser(
        "explain",
        help="Explain one finding with its import-edge and layer context.",
    )
    explain.add_argument("repository", help="Path to the repository to check.")
    explain.add_argument(
        "--config",
        default=None,
        help=f"Explicit config file (default: search for {CONFIG_FILENAME}).",
    )
    explain.add_argument(
        "--rule", required=True, help="Rule id of the finding, e.g. ARCH-001."
    )
    explain.add_argument(
        "--path",
        required=True,
        help="Repository-relative path of the finding location.",
    )
    explain.add_argument(
        "--line",
        type=int,
        default=None,
        help="Filter findings to this line number.",
    )
    explain.add_argument(
        "--format", choices=("text", "json"), default="text", help="Output format."
    )
    return parser


def _format_analyze_text(
    report: object, config_path: Path | None, policy_source: str
) -> str:
    from .application.analyze import AnalysisReport

    assert isinstance(report, AnalysisReport)
    repo = report.repository.summary()
    lines = [
        f"ArchGuard analysis: {report.config.project_name}",
        f"Repository: {repo['root']}",
        f"Config: {config_path if config_path else '(defaults, no archguard.toml found)'}",
        f"Files: {repo['file_count']} ({repo['total_bytes']} bytes)",
        "Languages:",
    ]
    languages: dict[str, int] = repo["languages"]
    if languages:
        lines.extend(f"  {name}: {count}" for name, count in languages.items())
    else:
        lines.append("  (none)")
    lines.append(f"Policy: {report.policy.name} ({policy_source})")
    lines.append(
        f"Rules: {len(report.policy.enabled_rules)}/{len(report.policy.rules)} enabled"
    )
    return "\n".join(lines)


def _format_rules_text(policy: Policy) -> str:
    lines = [f"Policy '{policy.name}' v{policy.version}: {len(policy.rules)} rule(s)"]
    for rule in policy.rules:
        state = "enabled" if rule.enabled else "disabled"
        lines.append(
            f"  [{rule.id}] {rule.title} "
            f"({rule.category.value}, {rule.severity.value}, "
            f"{rule.evaluation.value}, {state})"
        )
    return "\n".join(lines)


def _format_check_text(report, config_path: Path | None) -> str:
    lines = [
        f"ArchGuard check: {report.project}",
        f"Repository: {report.repository.summary()['root']}",
        f"Config: {config_path if config_path else '(defaults, no archguard.toml found)'}",
        f"Policy: {report.policy.name}",
        "",
        "Architecture topology:",
    ]
    if report.config.layers:
        for name, prefixes in report.config.layers:
            lines.append(f"  {name}: {', '.join(prefixes)}")
    else:
        lines.append("  (none configured)")
    lines.append("")
    lines.append("Analysis coverage:")
    stats = report.stats
    lines.append(f"  Modules: {stats['module_count']}")
    lines.append(
        f"  Import edges: {stats['import_edge_count']} "
        f"({stats['resolved_edge_count']} resolved, {stats['unresolved_edge_count']} unresolved)"
    )
    if stats["files_outside_layers"]:
        lines.append(
            "  Source files outside configured layers: "
            f"{stats['files_outside_layers']}"
        )
    lines.append(f"  Extraction warnings: {stats['extraction_warning_count']}")
    lines.append("")
    lines.append("Per-rule results:")
    for outcome in report.outcomes:
        marker = {
            RuleStatus.PASSED: "PASS",
            RuleStatus.VIOLATED: "VIOLATE",
            RuleStatus.SKIPPED: "SKIP   ",
            RuleStatus.ERROR: "ERROR  ",
        }[outcome.status]
        lines.append(
            f"  [{marker}] {outcome.rule.id} "
            f"({outcome.rule.severity.value}) {outcome.detail}"
        )
        for finding in outcome.findings:
            loc = finding.location.formatted()
            lines.append(f"      - {loc}: {finding.message}")
            lines.append(f"          evidence: {finding.evidence}")
            if finding.recommendation:
                lines.append(f"          recommendation: {finding.recommendation}")
    lines.append("")
    lines.append("Extraction warnings:")
    if report.extraction_warnings:
        for warning in report.extraction_warnings:
            lines.append(f"  - {warning.path}: {warning.reason}")
    else:
        lines.append("  (none)")
    lines.append("")
    gate = report.gate
    lines.append("Policy gate:")
    lines.append(f"  Result: {gate.result}")
    lines.append(f"  Threshold: {gate.threshold.value}")
    lines.append(
        f"  Highest finding severity: "
        f"{gate.highest_severity.value if gate.highest_severity else '(none)'}"
    )
    lines.append(f"  Evaluated rules: {gate.evaluated_rule_count}")
    lines.append(f"  Skipped rules: {gate.skipped_rule_count}")
    lines.append(f"  Rule errors: {gate.error_rule_count}")
    lines.append(f"  Findings: {gate.finding_count}")
    return "\n".join(lines)


def _format_explain_text(result: object) -> str:
    from .application.explain import ExplainResult

    assert isinstance(result, ExplainResult)
    lines = [f"ArchGuard explain: {result.rule_id}"]
    if not result.found:
        lines.append(
            f"No finding matched ({result.match_count} matches). "
            f"Available findings: {len(result.available)}"
        )
        for item in result.available:
            line = f":{item['line']}" if item["line"] is not None else ""
            lines.append(f"  {item['rule_id']} {item['path']}{line}")
        return "\n".join(lines)
    lines.append(f"Matches: {result.match_count}")
    for match in result.matches:
        finding = match["finding"]
        location = finding["location"]
        line = f":{location['line']}" if location["line"] is not None else ""
        lines.append(f"  {location['path']}{line} — {finding['message']}")
        lines.append(f"    Evidence: {finding['evidence']}")
        module = match["module"]
        if module is not None:
            lines.append(
                f"    Module: {module['path']} ({module['language']}, "
                f"{module['import_count']} imports)"
            )
        for edge in match["outgoing_edges"]:
            target = edge["resolved"] or f"{edge['target']} (unresolved)"
            lines.append(
                f"    -> {target} [{edge['target_layer'] or 'no layer'}] "
                f"line {edge['line']}"
            )
        if match["cycle"]:
            lines.append(f"    Cycle: {' -> '.join(match['cycle'])}")
    coverage = result.coverage
    lines.append(
        f"Coverage: {'complete' if coverage.get('complete') else 'incomplete'}"
    )
    return "\n".join(lines)


def cmd_analyze(args: argparse.Namespace) -> int:
    repo_root = Path(args.repository)
    if not repo_root.is_dir():
        print(f"error: not a directory: {repo_root}", file=sys.stderr)
        return 2
    try:
        if args.config:
            config = load_config(args.config)
            config_path = Path(args.config)
        else:
            config, config_path = load_effective_config(repo_root)
        policy, policy_source = load_policy(config, repo_root)
        report = analyze_repository(
            repo_root,
            config=config,
            policy=policy,
            reader=default_reader(config),
        )
    except (ConfigError, RuleDefinitionError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if args.format == "json":
        print(
            json.dumps(
                analysis_report_to_dict(report, policy_source=policy_source),
                indent=2,
            )
        )
    else:
        print(_format_analyze_text(report, config_path, policy_source))
    return 0


def _compose_check(args: argparse.Namespace):
    """Resolve config/policy and run the check use case (shared by commands).

    Raises ConfigError/RuleDefinitionError for usage errors and anything else
    for internal errors; callers map those to exit codes.
    """
    repo_root = Path(args.repository)
    if args.config:
        config = load_config(args.config)
        config_path = Path(args.config)
    else:
        config, config_path = load_effective_config(repo_root)
    fail_on = RuleSeverity(getattr(args, "fail_on", None) or RuleSeverity.ERROR.value)
    policy, _ = load_policy(config, repo_root)
    report = check_repository(
        repo_root,
        config=config,
        policy=policy,
        reader=default_reader(config),
        extractors=default_extractors(repo_root),
        evaluators=default_evaluators(),
        fail_on=fail_on,
        capabilities=EXTRACTOR_CAPABILITIES,
    )
    return report, config_path


def cmd_check(args: argparse.Namespace) -> int:
    repo_root = Path(args.repository)
    if not repo_root.is_dir():
        print(f"error: not a directory: {repo_root}", file=sys.stderr)
        return 2
    try:
        report, config_path = _compose_check(args)
    except (ConfigError, RuleDefinitionError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:  # internal ArchGuard error
        print(f"error: {exc}", file=sys.stderr)
        return 3
    if args.format == "json":
        print(
            json.dumps(
                check_report_to_dict(
                    report,
                    compact=False,
                    config_source=(
                        config_path.name if config_path is not None else None
                    ),
                ),
                indent=2,
            )
        )
    else:
        print(_format_check_text(report, config_path))
    return exit_code_for(report)


def cmd_explain(args: argparse.Namespace) -> int:
    repo_root = Path(args.repository)
    if not repo_root.is_dir():
        print(f"error: not a directory: {repo_root}", file=sys.stderr)
        return 2
    try:
        report, _ = _compose_check(args)
        result = explain_finding(report, args.rule, args.path, args.line)
    except (ConfigError, RuleDefinitionError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:  # internal ArchGuard error
        print(f"error: {exc}", file=sys.stderr)
        return 3
    if args.format == "json":
        print(
            json.dumps(
                explain_result_to_dict(result, project=report.project),
                indent=2,
            )
        )
    else:
        print(_format_explain_text(result))
    return 0


def cmd_rules(args: argparse.Namespace) -> int:
    try:
        if args.rules_dir:
            from .infrastructure.rule_loader import load_rules_dir

            policy = load_rules_dir(args.rules_dir)
            policy_source = args.rules_dir
        else:
            config_path = find_config(Path.cwd())
            config = load_config(config_path) if config_path else ArchguardConfig()
            policy, policy_source = load_policy(config, Path.cwd())
    except (ConfigError, RuleDefinitionError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if args.format == "json":
        print(json.dumps(rules_to_dict(policy, policy_source), indent=2))
    else:
        print(_format_rules_text(policy))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "analyze":
        return cmd_analyze(args)
    if args.command == "check":
        return cmd_check(args)
    if args.command == "rules":
        return cmd_rules(args)
    if args.command == "explain":
        return cmd_explain(args)
    parser.error(f"unknown command: {args.command}")
    return 2
