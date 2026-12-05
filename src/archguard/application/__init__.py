"""Application package: use cases orchestrating domain + injected adapters."""

from .analyze import AnalysisReport, analyze_repository
from .check import CheckReport, check_repository
from .evaluation import RuleEvaluator

__all__ = [
    "AnalysisReport",
    "analyze_repository",
    "CheckReport",
    "check_repository",
    "RuleEvaluator",
]
