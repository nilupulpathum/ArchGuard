"""Filesystem-backed repository reader.

Walks a repository directory and builds a language-agnostic
:class:`RepositoryModel` inventory. Deterministic output: files are sorted and
excluded paths are matched on repo-relative POSIX paths.
"""

from __future__ import annotations

import os
from collections.abc import Collection
from pathlib import Path, PurePosixPath

from ..domain.repository import RepositoryModel, SourceFile

UNKNOWN_LANGUAGE = "unknown"

EXTENSION_LANGUAGES: dict[str, str] = {
    ".py": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".mjs": "javascript",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".java": "java",
    ".kt": "kotlin",
    ".go": "go",
    ".rs": "rust",
    ".cs": "csharp",
    ".rb": "ruby",
    ".php": "php",
    ".swift": "swift",
    ".scala": "scala",
    ".c": "c",
    ".h": "c",
    ".cpp": "cpp",
    ".hpp": "cpp",
}

#: Directories never scanned, regardless of configuration.
DEFAULT_EXCLUDE_DIRS = frozenset(
    {
        ".git",
        "__pycache__",
        "node_modules",
        ".venv",
        "venv",
        "dist",
        "build",
        "target",
        ".tox",
        ".pytest_cache",
    }
)


def detect_language(filename: str) -> str:
    """Map a filename to a language via its extension."""
    return EXTENSION_LANGUAGES.get(Path(filename).suffix.lower(), UNKNOWN_LANGUAGE)


def _is_excluded(relative: PurePosixPath, exclude_paths: Collection[str]) -> bool:
    path = relative.as_posix()
    for excluded in exclude_paths:
        cleaned = excluded.strip().strip("/")
        if not cleaned:
            continue
        if path == cleaned or path.startswith(cleaned + "/"):
            return True
    return False


class FilesystemRepositoryReader:
    """Read a repository inventory from the local filesystem."""

    def __init__(self, exclude_paths: Collection[str] = ()) -> None:
        self._exclude_paths = tuple(exclude_paths)

    def read(self, root: str | Path) -> RepositoryModel:
        root_path = Path(root).resolve()
        if not root_path.is_dir():
            raise NotADirectoryError(f"not a directory: {root_path}")
        files: list[SourceFile] = []
        for dirpath, dirnames, filenames in os.walk(root_path):
            # Prune excluded directories before descending.
            dirnames[:] = sorted(
                name
                for name in dirnames
                if name not in DEFAULT_EXCLUDE_DIRS
                and not name.startswith(".")
                and not _is_excluded(
                    PurePosixPath(
                        Path(dirpath, name).resolve().relative_to(root_path).as_posix()
                    ),
                    self._exclude_paths,
                )
            )
            for filename in sorted(filenames):
                if filename.startswith("."):
                    continue
                full = Path(dirpath, filename)
                try:
                    relative = full.resolve().relative_to(root_path).as_posix()
                except ValueError:
                    continue
                if _is_excluded(PurePosixPath(relative), self._exclude_paths):
                    continue
                try:
                    size = full.stat().st_size
                except OSError:
                    continue
                files.append(
                    SourceFile(
                        path=relative,
                        language=detect_language(filename),
                        size_bytes=size,
                    )
                )
        files.sort(key=lambda item: item.path)
        return RepositoryModel(root=str(root_path), files=files)
