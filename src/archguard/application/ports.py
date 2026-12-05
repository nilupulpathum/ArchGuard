"""Ports the application layer depends on, implemented by adapters.

Defining the protocol here keeps the use cases free of concrete adapter imports
while still documenting the collaborator they expect.
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from ..domain.repository import RepositoryModel


class RepositoryReader(Protocol):
    """Read a repository inventory from a storage backend."""

    def read(self, root: str | Path) -> RepositoryModel:
        ...
