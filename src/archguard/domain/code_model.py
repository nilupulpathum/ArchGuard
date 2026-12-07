"""Code model: extracted code relationships (modules, imports, dependencies).

This model is deliberately independent of the Python AST and the filesystem.
It represents what the extractors have determined about a repository, nothing
more. Classes, functions, symbols, and call graphs are future work.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .repository import RepositoryModel


@dataclass(frozen=True)
class ImportEdge:
    """A single resolved or unresolved import relationship.

    ``importer`` is the repository-relative path of the importing module.
    ``target`` is the original import target as written in source.
    ``line`` is the source line of the import statement.
    ``resolved`` is the repository-relative path of the resolved target, or
    None when the target could not be resolved to a local module.
    ``language`` names the extractor language that produced the edge
    (``None`` when unknown, e.g. edges built by hand in tests).
    """

    importer: str
    target: str
    line: int
    resolved: str | None = None
    language: str | None = None

    def __post_init__(self) -> None:
        if not self.importer or not self.importer.strip():
            raise ValueError("importer must be a non-empty string")
        if not self.target or not self.target.strip():
            raise ValueError("target must be a non-empty string")
        if self.line < 1:
            raise ValueError(f"line must be positive, got {self.line!r}")
        if self.language is not None and not self.language.strip():
            raise ValueError("language must be a non-empty string when present")


@dataclass(frozen=True)
class CodeModule:
    """A single module and its import edges."""

    path: str
    language: str
    imports: tuple[ImportEdge, ...] = ()

    def __post_init__(self) -> None:
        imports = tuple(sorted(self.imports, key=lambda edge: (edge.line, edge.target)))
        object.__setattr__(self, "imports", imports)
        if not self.path or not self.path.strip():
            raise ValueError("path must be a non-empty string")


@dataclass(frozen=True)
class CodeModel:
    """Extracted code relationships for a whole repository.

    ``modules`` is keyed by repository-relative module path.
    """

    repository: RepositoryModel
    modules: dict[str, CodeModule] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "modules", dict(sorted(self.modules.items()))
        )

    def module(self, path: str) -> CodeModule | None:
        """Return the module at ``path``, or None if absent."""
        return self.modules.get(path)

    def imports_for(self, path: str) -> tuple[ImportEdge, ...]:
        """Return the import edges for ``path``, sorted deterministically.

        Returns an empty tuple when the module is unknown.
        """
        module = self.modules.get(path)
        if module is None:
            return ()
        return tuple(sorted(module.imports, key=lambda edge: (edge.line, edge.target)))

    def resolved_edges(self) -> tuple[ImportEdge, ...]:
        """Return all import edges that resolved to a local module, sorted."""
        edges = [
            edge
            for module in self.modules.values()
            for edge in module.imports
            if edge.resolved is not None
        ]
        return tuple(
            sorted(edges, key=lambda edge: (edge.importer, edge.line, edge.target))
        )

    def unresolved_edges(self) -> tuple[ImportEdge, ...]:
        """Return all import edges that did not resolve to a local module, sorted."""
        edges = [
            edge
            for module in self.modules.values()
            for edge in module.imports
            if edge.resolved is None
        ]
        return tuple(
            sorted(edges, key=lambda edge: (edge.importer, edge.line, edge.target))
        )

    def summary(self) -> dict[str, Any]:
        return {
            "repository": self.repository.summary(),
            "module_count": len(self.modules),
            "import_edge_count": sum(
                len(module.imports) for module in self.modules.values()
            ),
            "resolved_edge_count": len(self.resolved_edges()),
            "unresolved_edge_count": len(self.unresolved_edges()),
            "modules": sorted(self.modules.keys()),
        }
