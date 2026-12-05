"""Application use case: analyze a repository.

Produces a deterministic inventory report (files, languages, directories) plus
the policy that *will* be enforced once ``archguard check`` exists. No rule is
evaluated here.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..config import ArchguardConfig, load_effective_config
from ..domain.repository import RepositoryModel
from ..domain.rules import Policy
from ..infrastructure.filesystem import FilesystemRepositoryReader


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
            "note": "Rule evaluation ('archguard check') is not implemented yet.",
        }


def analyze_repository(
    repo_root: str | Path,
    config: ArchguardConfig | None = None,
    policy: Policy | None = None,
    reader: FilesystemRepositoryReader | None = None,
) -> AnalysisReport:
    """Inventory ``repo_root`` and attach the effective config and policy."""
    root = Path(repo_root)
    effective_config = config or load_effective_config(root)[0]
    active_reader = reader or FilesystemRepositoryReader(
        exclude_paths=effective_config.exclude_paths
    )
    repository = active_reader.read(root)
    if policy is None:
        from ..infrastructure.builtin_rules import builtin_policy

        policy = builtin_policy()
    return AnalysisReport(
        repository=repository, config=effective_config, policy=policy
    )
