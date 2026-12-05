"""Application use case: analyze a repository.

Produces a deterministic inventory report (files, languages, directories) plus
the policy that *will* be enforced by ``archguard check``. No rule is evaluated
here. Concrete adapters are injected by the composition root; the application
layer never imports them.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..config import ArchguardConfig, load_effective_config
from ..domain.builtin_rules import builtin_policy
from ..domain.repository import RepositoryModel
from ..domain.rules import Policy
from .ports import RepositoryReader


@dataclass(frozen=True)
class AnalysisReport:
    repository: RepositoryModel
    config: ArchguardConfig
    policy: Policy

    def summary(self) -> dict[str, Any]:
        return {
            "project": self.config.project_name,
            "repository": self.repository.summary(),
            "policy": self.policy.summary(),
            "note": "Rule evaluation is available via 'archguard check'.",
        }


def analyze_repository(
    repo_root: str | Path,
    *,
    config: ArchguardConfig | None = None,
    policy: Policy | None = None,
    reader: RepositoryReader,
) -> AnalysisReport:
    """Inventory ``repo_root`` and attach the effective config and policy."""
    root = Path(repo_root)
    effective_config = config or load_effective_config(root)[0]
    repository = reader.read(root)
    if policy is None:
        policy = builtin_policy()
    return AnalysisReport(
        repository=repository, config=effective_config, policy=policy
    )
