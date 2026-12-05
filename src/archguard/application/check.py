"""Application use case: check a repository against its policy.

Orchestrates config loading, policy resolution, repository inventory,
language extraction, rule evaluation, and the policy gate. Knows nothing
about Python AST or other parser internals.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping

from ..config import ArchguardConfig, load_effective_config
from ..domain.code_model import CodeModel
from ..domain.findings import RuleOutcome, RuleStatus
from ..domain.gate import GateReport, evaluate_gate
from ..domain.repository import RepositoryModel
from ..domain.rules import EvaluationMode, Policy
from ..infrastructure.extractors.python_imports import (
    ExtractionWarning,
    PythonImportExtractor,
    RepositoryExtraction,
    extract_repository,
)
from ..infrastructure.filesystem import FilesystemRepositoryReader
from ..infrastructure.builtin_rules import builtin_policy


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

    @property
    def project(self) -> str:
        return self.config.project_name

    @property
    def stats(self) -> dict[str, Any]:
        return {
            "module_count": self.code_model.summary()["module_count"],
            "import_edge_count": self.code_model.summary()["import_edge_count"],
            "resolved_edge_count": self.code_model.summary()["resolved_edge_count"],
            "unresolved_edge_count": self.code_model.summary()["unresolved_edge_count"],
            "unlayered_file_count": self._unlayered_file_count(),
            "extraction_warning_count": len(self.extraction_warnings),
            "rule_count": len(self.policy.rules),
            "enabled_rule_count": len(self.policy.enabled_rules),
            "evaluated_rule_count": self.gate.evaluated_rule_count,
            "skipped_rule_count": self.gate.skipped_rule_count,
            "error_rule_count": self.gate.error_rule_count,
            "finding_count": self.gate.finding_count,
        }

    def _unlayered_file_count(self) -> int:
        return sum(
            1
            for f in self.repository.files
            if f.language == "python"
            and self.config.layer_for_path(f.path) is None
            and self.config.layers
        )

    def summary(self) -> dict[str, Any]:
        return {
            "project": self.project,
            "policy": self.policy.summary(),
            "repository": self.repository.summary(),
            "code_model": self.code_model.summary(),
            "gate": {
                "result": self.gate.result,
                "threshold": self.gate.threshold.value,
                "highest_severity": (
                    self.gate.highest_severity.value
                    if self.gate.highest_severity is not None
                    else None
                ),
                "evaluated_rule_count": self.gate.evaluated_rule_count,
                "skipped_rule_count": self.gate.skipped_rule_count,
                "error_rule_count": self.gate.error_rule_count,
                "finding_count": self.gate.finding_count,
            },
            "stats": self.stats,
            "extraction_warnings": [
                {"path": w.path, "reason": w.reason}
                for w in self.extraction_warnings
            ],
            "outcomes": [
                {
                    "rule_id": o.rule.id,
                    "status": o.status,
                    "detail": o.detail,
                    "finding_count": o.finding_count,
                }
                for o in self.outcomes
            ],
        }


def check_repository(
    repo_root: str | Path,
    *,
    config: ArchguardConfig | None = None,
    policy: Policy | None = None,
    reader: FilesystemRepositoryReader | None = None,
    extractors: Mapping[str, object] | None = None,
    evaluators: Mapping[str, object] | None = None,
    fail_on: RuleSeverity | None = None,
) -> CheckReport:
    """Run the full deterministic check pipeline over ``repo_root``.

    All infrastructure collaborators are injectable so the use case is easy to
    test with fakes. No parser/AST details live here.
    """
    from ..domain.rules import RuleSeverity

    root = Path(repo_root)
    if config is None:
        config, _ = load_effective_config(root)
    if policy is None:
        policy = builtin_policy()
    if reader is None:
        reader = FilesystemRepositoryReader(exclude_paths=config.exclude_paths)
    if extractors is None:
        extractors = {"python": PythonImportExtractor(root)}
    if evaluators is None:
        from ..infrastructure.evaluators import EVALUATORS

        evaluators = EVALUATORS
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
    )


def _build_code_model(repository, extractors):
    modules = {}
    warnings: list[ExtractionWarning] = []
    python_files = sorted(
        (f for f in repository.files if f.language == "python"),
        key=lambda f: f.path,
    )
    extractor = extractors.get("python")
    if extractor is not None:
        result = extract_repository(repository, extractor)
        modules = result.modules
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
