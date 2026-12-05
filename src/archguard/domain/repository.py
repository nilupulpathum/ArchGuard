"""Language-agnostic repository model.

Milestone 1 only inventories a repository (files, languages, directories).
Parsing source into symbols/dependencies is a later milestone; this model is
the abstraction future language analyzers will enrich, not replace.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class SourceFile:
    """A single file in the repository."""

    path: str  # repo-relative POSIX path, e.g. "src/app/main.py"
    language: str  # e.g. "python"; "unknown" when not recognized
    size_bytes: int


@dataclass
class RepositoryModel:
    """An inventory of a repository's files."""

    root: str
    files: list[SourceFile] = field(default_factory=list)

    @property
    def file_count(self) -> int:
        return len(self.files)

    @property
    def total_bytes(self) -> int:
        return sum(f.size_bytes for f in self.files)

    def languages(self) -> dict[str, int]:
        """File counts per language, sorted most-common first."""
        counts: dict[str, int] = {}
        for source_file in self.files:
            counts[source_file.language] = counts.get(source_file.language, 0) + 1
        return dict(sorted(counts.items(), key=lambda item: (-item[1], item[0])))

    def directories(self) -> list[str]:
        """Sorted unique repo-relative directories containing files."""
        dirs = {f.path.rpartition("/")[0] for f in self.files if "/" in f.path}
        return sorted(dirs)

    def summary(self) -> dict[str, Any]:
        return {
            "root": self.root,
            "file_count": self.file_count,
            "total_bytes": self.total_bytes,
            "languages": self.languages(),
            "directories": self.directories(),
        }
