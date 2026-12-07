"""Domain package: pure models with no infrastructure dependencies."""

from .code_model import CodeModule, CodeModel, ImportEdge
from .findings import (
    Finding,
    Location,
    RuleOutcome,
    RuleStatus,
    finding_to_dict,
    rule_outcome_to_dict,
    severity_rank,
)
from .gate import GateReport, evaluate_gate
from .graph import find_cycles
from .repository import RepositoryModel, SourceFile
from .rules import (
    ArchitectureRule,
    EvaluationMode,
    Policy,
    RuleCategory,
    RuleDefinitionError,
    RuleSeverity,
    rule_from_dict,
    rule_to_dict,
)

__all__ = [
    "ArchitectureRule",
    "CodeModule",
    "CodeModel",
    "EvaluationMode",
    "GateReport",
    "Finding",
    "ImportEdge",
    "Location",
    "Policy",
    "RepositoryModel",
    "RuleCategory",
    "RuleDefinitionError",
    "RuleOutcome",
    "RuleSeverity",
    "RuleStatus",
    "SourceFile",
    "evaluate_gate",
    "finding_to_dict",
    "find_cycles",
    "rule_from_dict",
    "rule_outcome_to_dict",
    "rule_to_dict",
    "severity_rank",
]
