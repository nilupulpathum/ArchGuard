"""Load file-based rules (``*.toml``) into a :class:`Policy`.

Each rule file defines exactly one rule, e.g.::

    id = "ARCH-001"
    title = "Layered dependencies flow inward"
    description = "..."
    category = "architecture"   # architecture | solid | clean_code | ...
    severity = "error"          # error | warning | info (default: warning)
    evaluation = "deterministic"  # deterministic | llm-assisted | manual
    enabled = true
"""

from __future__ import annotations

import tomllib
from pathlib import Path

from ..domain.rules import ArchitectureRule, Policy, RuleDefinitionError, rule_from_dict


def load_rule_file(path: str | Path) -> ArchitectureRule:
    """Load a single rule file. Returns an ArchitectureRule."""
    rule_path = Path(path)
    try:
        with rule_path.open("rb") as handle:
            data = tomllib.load(handle)
    except FileNotFoundError:
        raise
    except tomllib.TOMLDecodeError as exc:
        raise RuleDefinitionError(
            f"invalid TOML in {rule_path}: {exc}"
        ) from exc
    except OSError as exc:
        raise RuleDefinitionError(f"cannot read {rule_path}: {exc}") from exc
    try:
        return rule_from_dict(data)
    except RuleDefinitionError as exc:
        raise RuleDefinitionError(f"invalid rule in {rule_path}: {exc}") from exc


def load_rules_dir(directory: str | Path, policy_name: str = "custom") -> Policy:
    """Load every ``*.toml`` file in a directory as one policy."""
    rules_dir = Path(directory)
    if not rules_dir.is_dir():
        raise RuleDefinitionError(f"rules directory not found: {rules_dir}")
    rules = []
    for rule_file in sorted(rules_dir.glob("*.toml")):
        loaded = load_rule_file(rule_file)
        rules.append(loaded)
    return Policy(name=policy_name, rules=rules)
