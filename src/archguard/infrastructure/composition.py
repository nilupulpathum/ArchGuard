"""Composition root: wire concrete adapters for the application use cases.

The application layer depends only on domain abstractions. This module is the
single place that knows which infrastructure implementations satisfy those
abstractions. Keeping wiring here keeps ``application/`` free of infrastructure
imports.
"""

from __future__ import annotations

from pathlib import Path

from ..config import ArchguardConfig
from .evaluators import EVALUATORS
from .extractors.python_imports import PythonImportExtractor
from .extractors.typescript_imports import TypeScriptImportExtractor
from .filesystem import FilesystemRepositoryReader


def default_reader(config: ArchguardConfig) -> FilesystemRepositoryReader:
    """Return the filesystem reader honoring the configured excludes."""
    return FilesystemRepositoryReader(exclude_paths=config.exclude_paths)


def default_extractors(root: str | Path) -> dict[str, object]:
    """Return the built-in extractor registry, keyed by language."""
    typescript = TypeScriptImportExtractor(root)
    return {
        "python": PythonImportExtractor(root),
        "typescript": typescript,
        "javascript": typescript,
    }


def default_evaluators() -> dict[str, object]:
    """Return a copy of the built-in deterministic evaluator registry."""
    return dict(EVALUATORS)
