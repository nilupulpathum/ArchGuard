"""Ports the application layer depends on, implemented by adapters.

Defining the protocol here keeps the use cases free of concrete adapter imports
while still documenting the collaborator they expect.
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from ..domain.extraction import ExtractionResult
from ..domain.repository import RepositoryModel, SourceFile


class RepositoryReader(Protocol):
    """Read a repository inventory from a storage backend."""

    def read(self, root: str | Path) -> RepositoryModel:
        ...


class LanguageExtractor(Protocol):
    """Extract one module (import edges) from one source file.

    ``extract`` never raises for a bad file: it returns no module plus a
    warning. Resolution is conservative: ambiguous or external targets stay
    unresolved (``resolved=None``); no edge is invented.
    """

    def extract(self, source_file: SourceFile) -> ExtractionResult:
        ...
