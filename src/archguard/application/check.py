"""Application use case: check a repository against its policy.

Orchestrates config loading, policy resolution, repository inventory,
language extraction, rule evaluation, and the policy gate. Concrete adapters
(reader, extractors, evaluators) are injected by the composition root; this
module never imports concrete adapters.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping

from ..config import ArchguardConfig, load_effective_config
from ..domain.builtin_rules import builtin_policy
from ..domain.code_model import CodeModel
from ..domain.extraction import ExtractionWarning
from ..domain.findings import RuleOutcome, RuleStatus
from ..domain.gate import GateReport, evaluate_gate
from ..domain.repository import RepositoryModel
from ..domain.rules import EvaluationMode, Policy, RuleSeverity
from .ports import RepositoryReader


@dataclass(frozen=True)
class CheckReport:
    """Structured result of ``check_repository``."""

    config: ArchguardConfig
    repository: RepositoryModel
    policy: Policy
    code_model: CodeModel
    outcomes: tuple[RuleOutcome, ...]
    gate: GateReport
    extraction_warnings: tuple[ExtractionWarning, ...] = ()
    capabilities: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)

    @property
    def project(self) -> str:
        return self.config.project_name

    @property
    def topology_configured(self) -> bool:
        return bool(self.config.layers)

    @property
    def files_outside_layers(self) -> int:
        """Inventoried source files that no configured layer claims.

        ``unknown`` files (for example Markdown or TOML) are not source files,
        so they never count. When no topology is configured the count is 0 and
        ``topology_configured`` is false.
        """
        if not self.config.layers:
            return 0
        return sum(
            1
            for source_file in self.repository.files
            if source_file.language != "unknown"
            and self.config.layer_for_path(source_file.path) is None
        )

    @property
    def stats(self) -> dict[str, Any]:
        return {
            "module_count": self.code_model.summary()["module_count"],
            "import_edge_count": self.code_model.summary()["import_edge_count"],
            "resolved_edge_count": self.code_model.summary()["resolved_edge_count"],
            "unresolved_edge_count": self.code_model.summary()["unresolved_edge_count"],
            "files_outside_layers": self.files_outside_layers,
            "extraction_warning_count": len(self.extraction_warnings),
            "rule_count": len(self.policy.rules),
            "enabled_rule_count": len(self.policy.enabled_rules),
            "evaluated_rule_count": self.gate.evaluated_rule_count,
            "skipped_rule_count": self.gate.skipped_rule_count,
            "error_rule_count": self.gate.error_rule_count,
            "finding_count": self.gate.finding_count,
        }


def check_repository(
    repo_root: str | Path,
    *,
    config: ArchguardConfig | None = None,
    policy: Policy | None = None,
    reader: RepositoryReader,
    extractors: Mapping[str, object],
    evaluators: Mapping[str, object],
    fail_on: RuleSeverity | None = None,
    capabilities: Mapping[str, Mapping[str, Any]] | None = None,
) -> CheckReport:
    """Run the full deterministic check pipeline over ``repo_root``.

    All collaborators are injected so the use case is easy to test with fakes.
    No parser/AST details or concrete adapter imports live here.
    """
    root = Path(repo_root)
    if config is None:
        config, _ = load_effective_config(root)
    if policy is None:
        policy = builtin_policy()
    if fail_on is None:
        fail_on = RuleSeverity.ERROR

    repository = reader.read(root)

    # 4-5. Run extractors and build the code model.
    code_model, warnings = _build_code_model(repository, extractors)

    # 6-7. Execute eligible rule evaluators.
    outcomes = _evaluate_rules(policy, code_model, config, evaluators)

    # 8. Evaluate the policy gate.
    gate = evaluate_gate(outcomes, fail_on=fail_on)

    return CheckReport(
        config=config,
        repository=repository,
        policy=policy,
        code_model=code_model,
        outcomes=tuple(outcomes),
        gate=gate,
        extraction_warnings=tuple(warnings),
        capabilities=dict(capabilities or {}),
    )


def _build_code_model(repository, extractors):
    modules = {}
    warnings: list[ExtractionWarning] = []
    by_language: dict[str, list] = {}
    for source_file in repository.files:
        by_language.setdefault(source_file.language, []).append(source_file)
    for language in sorted(by_language):
        extractor = extractors.get(language)
        if extractor is None:
            continue
        for source_file in sorted(by_language[language], key=lambda f: f.path):
            result = extractor.extract(source_file)
            if result.succeeded and result.module is not None:
                modules[result.module.path] = result.module
            warnings.extend(result.warnings)
    code_model = CodeModel(repository=repository, modules=modules)
    return code_model, warnings


def _evaluate_rules(policy, code_model, config, evaluators):
    outcomes = []
    for rule in policy.rules:
        if not rule.enabled:
            outcomes.append(
                RuleOutcome(
                    rule=rule,
                    status=RuleStatus.SKIPPED,
                    detail="rule disabled",
                )
            )
            continue
        if rule.evaluation in (EvaluationMode.LLM_ASSISTED, EvaluationMode.MANUAL):
            outcomes.append(
                RuleOutcome(
                    rule=rule,
                    status=RuleStatus.SKIPPED,
                    detail=f"{rule.evaluation.value} rules are not evaluated in M2",
                )
            )
            continue
        evaluator = evaluators.get(rule.id)
        if evaluator is None:
            outcomes.append(
                RuleOutcome(
                    rule=rule,
                    status=RuleStatus.SKIPPED,
                    detail="no registered deterministic evaluator",
                )
            )
            continue
        try:
            outcome = evaluator(rule, code_model, config)
        except Exception as exc:  # contain evaluator failures as rule errors
            outcome = RuleOutcome(
                rule=rule,
                status=RuleStatus.ERROR,
                detail=f"evaluator raised {type(exc).__name__}: {exc}",
            )
        outcomes.append(outcome)
    return outcomes
