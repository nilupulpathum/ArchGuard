"""Infrastructure adapter: resolve which policy applies to a repository.

Policy resolution reads TOML rule files, so it belongs with the adapters. The
application layer receives the resolved :class:`Policy` as an injected value.
"""

from __future__ import annotations

from pathlib import Path

from ..config import ArchguardConfig
from ..domain.builtin_rules import builtin_policy
from ..domain.rules import Policy
from .rule_loader import load_rules_dir


def load_policy(config: ArchguardConfig, repo_root: str | Path) -> tuple[Policy, str]:
    """Return ``(policy, source)`` where source describes where it came from.

    Uses the built-in default policy unless the config points at a directory
    of ``*.toml`` rule files.
    """
    if config.rules_dir:
        rules_path = Path(repo_root) / config.rules_dir
        policy = load_rules_dir(rules_path, policy_name=config.policy_name)
        return policy, str(rules_path)
    policy = builtin_policy()
    return policy, f"builtin:{policy.name}"
