"""Locate packaged skill and adapter files."""

from __future__ import annotations

from importlib import resources
from typing import Iterator

IGNORED_NAMES = {"__init__.py", "__pycache__"}
IGNORED_SUFFIXES = {".pyc", ".pyo"}


def _walk(node, prefix: str = "") -> Iterator[tuple[str, bytes]]:
    for child in sorted(node.iterdir(), key=lambda item: item.name):
        name = child.name
        if name in IGNORED_NAMES or child.name.endswith(tuple(IGNORED_SUFFIXES)):
            continue
        relative = f"{prefix}{name}"
        if child.is_dir():
            yield from _walk(child, relative + "/")
        elif child.is_file():
            yield relative, child.read_bytes()


def skill_files() -> list[tuple[str, bytes]]:
    """Return every installable skill file as ``(relative_path, bytes)``."""
    root = resources.files("archguard_skill")
    return list(_walk(root))


def adapter_text(relative_path: str) -> str:
    """Read an adapter snippet shipped with the installer."""
    root = resources.files("archguard_installer").joinpath("adapters")
    return root.joinpath(relative_path).read_text(encoding="utf-8")
