"""Rule evaluation protocol.

The application layer defines this protocol; concrete evaluators live in
the adapter layer. The protocol keeps the application layer free of individual
rule implementations.
"""

from __future__ import annotations

from typing import Protocol

from ..config import ArchguardConfig
from ..domain.code_model import CodeModel
from ..domain.findings import RuleOutcome
from ..domain.rules import ArchitectureRule


class RuleEvaluator(Protocol):
    """Evaluate a single :class:`ArchitectureRule` against a :class:`CodeModel`.

    Returns a :class:`RuleOutcome`. Evaluators must never raise; they contain
    their own exceptions and report them as rule errors.
    """

    def __call__(
        self,
        rule: ArchitectureRule,
        model: CodeModel,
        config: ArchguardConfig | None = None,
    ) -> RuleOutcome:
        ...
