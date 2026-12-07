"""Resolve Python import targets to repository-relative paths.

Parsing (``ast``) lives in ``python_imports.py``; deciding what a target
*means* lives here. Both stay conservative: only return a path when the
module or package clearly exists in the repository. External and ambiguous
targets stay ``None`` — no edge is ever invented.
"""

from __future__ import annotations

from pathlib import Path


class PythonModuleResolver:
    """Map Python import targets onto files in the repository."""

    def __init__(self, repo_root: str | Path) -> None:
        self._repo_root = Path(repo_root).resolve()

    def resolve_absolute(self, target: str) -> str | None:
        """Resolve a dotted target (``pkg.sub.thing``) to a path, or None."""
        parts = target.split(".")
        # Try the module as a file (parts joined, plus .py).
        for i in range(len(parts), 0, -1):
            candidate = "/".join(parts[:i]) + ".py"
            if self._exists_local(candidate):
                return candidate
        # Try as a package (candidate/__init__.py).
        candidate = "/".join(parts) + "/__init__.py"
        if self._exists_local(candidate):
            return "/".join(parts)
        return None

    def resolve_relative(
        self, importer: str, level: int, module: str | None, name: str
    ) -> str | None:
        """Resolve a relative import to a repo-relative path, or None.

        ``from .X import Y`` depends on module ``X`` itself; ``from . import
        Y`` depends on submodule ``Y`` of the current package.
        """
        package = self._resolve_relative_module(module, level, importer)
        if package is None:
            return None
        if module is not None:
            candidate = f"{package}.py"
            if self._exists_local(candidate):
                return candidate
            candidate = f"{package}/__init__.py"
            if self._exists_local(candidate):
                return package
            return None
        candidate = f"{package}/{name}.py"
        if self._exists_local(candidate):
            return candidate
        candidate = f"{package}/{name}/__init__.py"
        if self._exists_local(candidate):
            return f"{package}/{name}"
        return None

    def _resolve_relative_module(
        self, module: str | None, level: int, importer: str
    ) -> str | None:
        """Resolve the package a relative import points to, or None."""
        importer_parts = importer.split("/")[:-1]  # drop file name
        base_parts = importer_parts[: len(importer_parts) - (level - 1)] if level > 1 else importer_parts
        if len(base_parts) < 1:
            return None
        if module:
            base_parts = base_parts + module.split(".")
        return "/".join(base_parts)

    def _exists_local(self, repo_relative: str) -> bool:
        return (self._repo_root / repo_relative).is_file()
