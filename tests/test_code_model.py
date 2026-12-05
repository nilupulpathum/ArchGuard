"""Tests for the CodeModel domain models."""

import unittest

from archguard.domain.code_model import CodeModule, CodeModel, ImportEdge
from archguard.domain.repository import RepositoryModel, SourceFile


def _module(path, imports=()):
    return CodeModule(path=path, language="python", imports=tuple(imports))


class ImportEdgeTests(unittest.TestCase):
    def test_valid_edge(self):
        edge = ImportEdge(
            importer="src/domain/order.py",
            target="ui.views",
            line=3,
            resolved="src/ui/views.py",
        )
        self.assertEqual(edge.resolved, "src/ui/views.py")

    def test_unresolved_edge(self):
        edge = ImportEdge(
            importer="src/domain/order.py",
            target="some.external.package",
            line=1,
            resolved=None,
        )
        self.assertIsNone(edge.resolved)

    def test_empty_importer_rejected(self):
        with self.assertRaises(ValueError):
            ImportEdge(importer="", target="x", line=1)

    def test_empty_target_rejected(self):
        with self.assertRaises(ValueError):
            ImportEdge(importer="a.py", target="", line=1)

    def test_non_positive_line_rejected(self):
        with self.assertRaises(ValueError):
            ImportEdge(importer="a.py", target="x", line=0)


class CodeModuleTests(unittest.TestCase):
    def test_module_defaults(self):
        mod = _module("src/domain/order.py")
        self.assertEqual(mod.imports, ())

    def test_module_sorts_imports(self):
        mod = CodeModule(
            path="a.py",
            language="python",
            imports=(
                ImportEdge("a.py", "b", 2, "b.py"),
                ImportEdge("a.py", "a", 1, "a.py"),
            ),
        )
        self.assertEqual([e.target for e in mod.imports], ["a", "b"])


class CodeModelTests(unittest.TestCase):
    def _repo(self):
        return RepositoryModel(
            root="/tmp/repo",
            files=[
                SourceFile(path="src/a.py", language="python", size_bytes=10),
                SourceFile(path="src/b.py", language="python", size_bytes=10),
            ],
        )

    def test_empty_model(self):
        model = CodeModel(repository=self._repo())
        self.assertEqual(model.modules, {})
        self.assertEqual(model.resolved_edges(), ())

    def test_module_and_edges(self):
        model = CodeModel(
            repository=self._repo(),
            modules={
                "src/a.py": _module(
                    "src/a.py",
                    [ImportEdge("src/a.py", "b", 1, "src/b.py")],
                ),
                "src/b.py": _module("src/b.py"),
            },
        )
        self.assertEqual(model.module("src/a.py").imports[0].resolved, "src/b.py")
        self.assertIsNone(model.module("missing.py"))
        self.assertEqual(len(model.resolved_edges()), 1)
        self.assertEqual(len(model.unresolved_edges()), 0)

    def test_unresolved_edge(self):
        model = CodeModel(
            repository=self._repo(),
            modules={
                "src/a.py": _module(
                    "src/a.py",
                    [ImportEdge("src/a.py", "external.lib", 1, None)],
                ),
            },
        )
        self.assertEqual(len(model.unresolved_edges()), 1)
        self.assertEqual(len(model.resolved_edges()), 0)

    def test_outputs_are_deterministic_and_sorted(self):
        model = CodeModel(
            repository=self._repo(),
            modules={
                "src/b.py": _module("src/b.py"),
                "src/a.py": _module("src/a.py"),
            },
        )
        self.assertEqual(list(model.modules.keys()), ["src/a.py", "src/b.py"])
        edges = model.resolved_edges()
        self.assertEqual(edges, tuple(sorted(edges, key=lambda e: (e.importer, e.line, e.target))))

    def test_summary_shape(self):
        model = CodeModel(
            repository=self._repo(),
            modules={
                "src/a.py": _module(
                    "src/a.py",
                    [ImportEdge("src/a.py", "b", 1, "src/b.py")],
                ),
            },
        )
        summary = model.summary()
        self.assertEqual(summary["module_count"], 1)
        self.assertEqual(summary["import_edge_count"], 1)
        self.assertEqual(summary["resolved_edge_count"], 1)
        self.assertEqual(summary["unresolved_edge_count"], 0)


if __name__ == "__main__":
    unittest.main()
