"""Python import extractor using the standard-library ``ast`` module.

Conservative by design: resolve imports only when there is sufficient evidence.
Ambiguous or dynamic imports stay unresolved. Extraction problems are reported
as warnings with file and reason information; a failed file never crashes the
whole repository analysis and never silently becomes a successful analysis.
"""

from __future__ import annotations

import ast
import os
from pathlib import Path, PurePosixPath

from ...domain.code_model import CodeModule, ImportEdge
from ...domain.extraction import (
    ExtractionResult,
    ExtractionWarning,
    RepositoryExtraction,
)
from .python_resolver import PythonModuleResolver

# ``ExtractionWarning``, ``ExtractionResult``, and ``RepositoryExtraction`` are
# re-exported here for compatibility; they now live in the domain layer
# because extraction outcomes are not infrastructure.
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
        self._resolver = PythonModuleResolver(self._repo_root)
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
                        resolved=self._resolver.resolve_absolute(alias.name),
                        language="python",
                    )
            elif isinstance(node, ast.ImportFrom):
                for alias in node.names:
                    name = alias.name if alias.name != "*" else "*"
                    if node.level == 0:
                        # Absolute import: ``from pkg.sub import thing``.
                        target = f"{node.module}.{name}"
                        resolved = self._resolver.resolve_absolute(target)
                    else:
                        # Relative import: ``from .pkg import thing``.
                        resolved = self._resolver.resolve_relative(
                            importer, node.level, node.module, name
                        )
                        target = (
                            f".{name}" if node.module is None else f"{node.module}.{name}"
                        )
                    yield ImportEdge(
                        importer=importer,
                        target=target,
                        line=node.lineno,
                        resolved=resolved,
                        language="python",
                    )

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
