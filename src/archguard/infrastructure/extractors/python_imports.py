"""Python import extractor using the standard-library ``ast`` module.

Conservative by design: resolve imports only when there is sufficient evidence.
Ambiguous or dynamic imports stay unresolved. Extraction problems are reported
as warnings with file and reason information; a failed file never crashes the
whole repository analysis and never silently becomes a successful analysis.
"""

from __future__ import annotations

import ast
import os
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

from ...domain.code_model import CodeModule, ImportEdge
from ...domain.extraction import ExtractionWarning

# ``ExtractionWarning`` is re-exported here for compatibility; it now lives in
# the domain layer because extraction outcomes are not infrastructure.
__all__ = [
    "DEFAULT_MAX_FILE_BYTES",
    "ExtractionResult",
    "ExtractionWarning",
    "PythonImportExtractor",
    "RepositoryExtraction",
    "extract_repository",
]

#: Files larger than this are skipped with a warning instead of parsed.
DEFAULT_MAX_FILE_BYTES = 1024 * 1024


@dataclass(frozen=True)
class ExtractionResult:
    """Outcome of extracting one Python file."""

    module: CodeModule | None
    warnings: tuple[ExtractionWarning, ...] = ()

    @property
    def succeeded(self) -> bool:
        return self.module is not None


class PythonImportExtractor:
    """Extract import dependencies from Python source files."""

    def __init__(
        self,
        repo_root: str | Path,
        *,
        max_file_bytes: int = DEFAULT_MAX_FILE_BYTES,
    ) -> None:
        if max_file_bytes < 0:
            raise ValueError("max_file_bytes must be non-negative")
        self._repo_root = Path(repo_root).resolve()
        self._max_file_bytes = max_file_bytes

    def extract(self, source_file) -> ExtractionResult:
        """Extract imports from a single :class:`SourceFile`.

        Returns a module with import edges plus any extraction warnings.
        Unreadable files, oversized files, and syntax errors produce a warning
        and no module.
        """
        if source_file.size_bytes > self._max_file_bytes:
            return ExtractionResult(
                module=None,
                warnings=(
                    ExtractionWarning(
                        path=source_file.path,
                        reason=(
                            f"file too large: {source_file.size_bytes} bytes "
                            f"(limit {self._max_file_bytes})"
                        ),
                    ),
                ),
            )
        path = Path(source_file.path)
        full = self._repo_root / path
        try:
            text = full.read_text(encoding="utf-8")
        except OSError as exc:
            return ExtractionResult(
                module=None,
                warnings=(
                    ExtractionWarning(
                        path=source_file.path,
                        reason=f"unreadable file: {exc}",
                    ),
                ),
            )
        try:
            tree = ast.parse(text, filename=str(full))
        except SyntaxError as exc:
            return ExtractionResult(
                module=None,
                warnings=(
                    ExtractionWarning(
                        path=source_file.path,
                        reason=f"syntax error: {exc}",
                    ),
                ),
            )
        edges = tuple(self._extract_edges(tree, path.as_posix()))
        module = CodeModule(
            path=str(PurePosixPath(path.as_posix())),
            language=source_file.language,
            imports=edges,
        )
        return ExtractionResult(module=module)

    def _extract_edges(self, tree: ast.AST, importer: str):
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    yield ImportEdge(
                        importer=importer,
                        target=alias.name,
                        line=node.lineno,
                        resolved=self._resolve(alias.name, importer),
                    )
            elif isinstance(node, ast.ImportFrom):
                for alias in node.names:
                    name = alias.name if alias.name != "*" else "*"
                    if node.level == 0:
                        # Absolute import: ``from pkg.sub import thing``.
                        target = f"{node.module}.{name}"
                        resolved = self._resolve(target, importer)
                    else:
                        # Relative import: ``from .pkg import thing``.
                        resolved = self._resolve_relative_member(
                            node.module, node.level, importer, name
                        )
                        target = (
                            f".{name}" if node.module is None else f"{node.module}.{name}"
                        )
                    yield ImportEdge(
                        importer=importer,
                        target=target,
                        line=node.lineno,
                        resolved=resolved,
                    )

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

    def _resolve_relative_member(
        self, module: str | None, level: int, importer: str, name: str
    ) -> str | None:
        """Resolve a relative import to a repo-relative path, or None.

        ``from .X import Y`` depends on module ``X`` itself; ``from . import
        Y`` depends on submodule ``Y`` of the current package.
        """
        package = self._resolve_relative_module(module, level, importer)
        if package is None:
            return None
        if module is not None:
            # ``from .X import Y``: the dependency is on module X itself.
            candidate = f"{package}.py"
            if self._exists_local(candidate):
                return candidate
            candidate = f"{package}/__init__.py"
            if self._exists_local(candidate):
                return package
            return None
        # ``from . import Y``: Y is a submodule of the current package.
        candidate = f"{package}/{name}.py"
        if self._exists_local(candidate):
            return candidate
        candidate = f"{package}/{name}/__init__.py"
        if self._exists_local(candidate):
            return f"{package}/{name}"
        return None


    def _resolve(self, target: str, importer: str) -> str | None:
        """Resolve an import target to a repo-relative path, or None.

        Conservative: only returns a path when the module or package clearly
        exists in the repository. External and ambiguous targets stay None.
        """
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

    def _exists_local(self, repo_relative: str) -> bool:
        return (self._repo_root / repo_relative).is_file()


@dataclass(frozen=True)
class RepositoryExtraction:
    """Result of extracting every Python file in a repository."""

    modules: dict[str, CodeModule]
    warnings: tuple[ExtractionWarning, ...]

    @property
    def module_count(self) -> int:
        return len(self.modules)

    @property
    def warning_count(self) -> int:
        return len(self.warnings)

    def to_code_model(self, repository) -> Any:
        from ...domain.code_model import CodeModel

        return CodeModel(repository=repository, modules=self.modules)


def extract_repository(repository, extractor) -> RepositoryExtraction:
    """Extract imports for every Python file in ``repository``.

    Files are processed in sorted order for deterministic output. Each file is
    handled independently so one bad file never stops the rest.
    """
    modules: dict[str, CodeModule] = {}
    warnings: list[ExtractionWarning] = []
    python_files = sorted(
        (f for f in repository.files if f.language == "python"),
        key=lambda f: f.path,
    )
    for source_file in python_files:
        result = extractor.extract(source_file)
        if result.succeeded and result.module is not None:
            modules[result.module.path] = result.module
        warnings.extend(result.warnings)
    return RepositoryExtraction(
        modules=modules,
        warnings=tuple(warnings),
    )
