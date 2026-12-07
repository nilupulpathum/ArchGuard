"""Domain types for extraction results.

Extraction warnings describe an analysis outcome, not an infrastructure
detail. Keeping them in the domain lets the application layer report a failed
file without importing a concrete extractor. ``ExtractionResult`` lives here
for the same reason: the application layer dispatches extractors through a
port and only needs the shape of what they return.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .code_model import CodeModule


@dataclass(frozen=True)
class ExtractionWarning:
    """A problem encountered while extracting a single file."""

    path: str
    reason: str


@dataclass(frozen=True)
class ExtractionResult:
    """Outcome of extracting a single source file."""

    module: CodeModule | None
    warnings: tuple[ExtractionWarning, ...] = ()

    @property
    def succeeded(self) -> bool:
        return self.module is not None


@dataclass(frozen=True)
class RepositoryExtraction:
    """Result of extracting every supported file in a repository."""

    modules: dict[str, CodeModule]
    warnings: tuple[ExtractionWarning, ...]

    @property
    def module_count(self) -> int:
        return len(self.modules)

    @property
    def warning_count(self) -> int:
        return len(self.warnings)

    def to_code_model(self, repository: Any) -> Any:
        from .code_model import CodeModel

        return CodeModel(repository=repository, modules=self.modules)
