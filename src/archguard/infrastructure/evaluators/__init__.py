"""Rule evaluators.

Concrete evaluators live in the infrastructure layer. The registry is a simple
explicit mapping from rule id to evaluator function — no discovery, no DI.
"""

from .cycles import evaluate_cycles
from .layering import evaluate_layering

EVALUATORS: dict[str, object] = {
    "ARCH-001": evaluate_layering,
    "ARCH-002": evaluate_cycles,
}

__all__ = ["EVALUATORS", "evaluate_cycles", "evaluate_layering"]
