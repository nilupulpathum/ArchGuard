"""TypeScript/JavaScript import extractor using conservative regex matching.

No parser dependency: the stdlib has no TS parser, so import specifiers are
matched with regular expressions over comment-stripped text. Conservative by
design: only relative specifiers (``./``, ``../``) resolve to repository
files. Bare specifiers (``node_modules``, ``node:``, URLs) stay unresolved
and are counted, never invented as edges. A dynamic or oddly formatted import
that the patterns miss simply produces no edge — under-reporting, never a
false dependency.
"""

from __future__ import annotations

import re
from pathlib import Path, PurePosixPath

from ...domain.code_model import CodeModule, ImportEdge
from ...domain.extraction import (
    ExtractionResult,
    ExtractionWarning,
)

__all__ = [
    "DEFAULT_MAX_FILE_BYTES",
    "TypeScriptImportExtractor",
    "TypeScriptModuleResolver",
]

#: Files larger than this are skipped with a warning instead of scanned.
DEFAULT_MAX_FILE_BYTES = 1024 * 1024

#: Extensions probed when a specifier has no extension (or a .js-style one).
PROBE_EXTENSIONS = (".ts", ".tsx", ".js", ".jsx", ".mjs")

_BLOCK_COMMENT = re.compile(r"/\*.*?\*/", re.DOTALL)
_FROM_IMPORT = re.compile(
    r"""(?:import|export)\s+[^'";]*?\sfrom\s*['"]([^'"]+)['"]""",
    re.DOTALL,
)
_SIDE_EFFECT_IMPORT = re.compile(r"""import\s*['"]([^'"]+)['"]""")
_REQUIRE = re.compile(r"""require\(\s*['"]([^'"]+)['"]\s*\)""")
_DYNAMIC_IMPORT = re.compile(r"""import\(\s*['"]([^'"]+)['"]\s*\)""")


class TypeScriptModuleResolver:
    """Map TS/JS import specifiers onto files in the repository."""

    def __init__(self, repo_root: str | Path) -> None:
        self._repo_root = Path(repo_root).resolve()

    def resolve(self, spec: str, importer: str) -> str | None:
        """Resolve ``spec`` imported by ``importer`` to a path, or None.

        Only relative specifiers resolve. The literal path is tried first,
        then stem-plus-extension and directory-index probes. ``node_modules``,
        bare packages, absolute paths, and URLs never resolve.
        """
        if not (spec.startswith("./") or spec.startswith("../")):
            return None
        base = PurePosixPath(importer).parent
        joined = PurePosixPath(str(base / spec))
        # Normalize ``.`` and ``..`` without touching the filesystem.
        parts: list[str] = []
        for part in joined.parts:
            if part in (".", ""):
                continue
            if part == "..":
                if parts:
                    parts.pop()
                continue
            parts.append(part)
        normalized = "/".join(parts)
        candidates = [normalized]
        stem, dot, suffix = normalized.rpartition(".")
        if dot and "/" not in suffix:
            # Specifier already has an extension: also try the TS/JS stems so
            # ``./foo.js`` can refer to ``foo.ts`` (TS ``allowJs`` style).
            candidates.extend(f"{stem}{ext}" for ext in PROBE_EXTENSIONS)
        else:
            candidates.extend(f"{normalized}{ext}" for ext in PROBE_EXTENSIONS)
        candidates.extend(f"{normalized}/index{ext}" for ext in PROBE_EXTENSIONS)
        for candidate in candidates:
            if self._exists_local(candidate):
                return candidate
        return None

    def _exists_local(self, repo_relative: str) -> bool:
        return (self._repo_root / repo_relative).is_file()


def _strip_comments(text: str) -> str:
    """Remove block comments and full-line ``//`` comments."""
    text = _BLOCK_COMMENT.sub("", text)
    return "\n".join(
        "" if line.lstrip().startswith("//") else line
        for line in text.split("\n")
    )


def _specifiers(text: str) -> list[tuple[str, int]]:
    """Return ``(specifier, line)`` pairs in source order, deduplicated."""
    found: list[tuple[int, int, str, int]] = []
    seen: set[tuple[int, int]] = set()
    for pattern in (_FROM_IMPORT, _SIDE_EFFECT_IMPORT, _REQUIRE, _DYNAMIC_IMPORT):
        for match in pattern.finditer(text):
            span = match.span(1)
            if span in seen:
                continue
            seen.add(span)
            line = text.count("\n", 0, span[0]) + 1
            found.append((span[0], span[1], match.group(1), line))
    found.sort()
    return [(spec, line) for _, _, spec, line in found]


class TypeScriptImportExtractor:
    """Extract import dependencies from TypeScript/JavaScript source files."""

    def __init__(
        self,
        repo_root: str | Path,
        *,
        max_file_bytes: int = DEFAULT_MAX_FILE_BYTES,
    ) -> None:
        if max_file_bytes < 0:
            raise ValueError("max_file_bytes must be non-negative")
        self._repo_root = Path(repo_root).resolve()
        self._resolver = TypeScriptModuleResolver(self._repo_root)
        self._max_file_bytes = max_file_bytes

    def extract(self, source_file) -> ExtractionResult:
        """Extract imports from a single :class:`SourceFile`.

        Oversized and unreadable files produce a warning and no module, mirroring
        the Python extractor contract.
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
        full = self._repo_root / Path(source_file.path)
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
        edges = tuple(
            ImportEdge(
                importer=source_file.path,
                target=spec,
                line=line,
                resolved=self._resolver.resolve(spec, source_file.path),
                language=source_file.language,
            )
            for spec, line in _specifiers(_strip_comments(text))
        )
        module = CodeModule(
            path=str(PurePosixPath(source_file.path)),
            language=source_file.language,
            imports=edges,
        )
        return ExtractionResult(module=module)
