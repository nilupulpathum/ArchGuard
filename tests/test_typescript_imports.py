"""Tests for the TypeScript/JavaScript extractor and resolver."""

import tempfile
import unittest
from pathlib import Path

from archguard.domain.repository import SourceFile
from archguard.infrastructure.extractors.typescript_imports import (
    TypeScriptImportExtractor,
    TypeScriptModuleResolver,
)


def _write(root: Path, relative: str, content: str) -> None:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _source(root: Path, relative: str, language: str = "typescript") -> SourceFile:
    return SourceFile(
        path=relative, language=language, size_bytes=(root / relative).stat().st_size
    )


class ResolverTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        _write(self.root, "src/a.ts", "export const a = 1;\n")
        _write(self.root, "src/dir/index.ts", "export const d = 1;\n")
        _write(self.root, "src/dir/util.ts", "export const u = 1;\n")
        self.resolver = TypeScriptModuleResolver(self.root)

    def test_relative_file_resolves(self):
        self.assertEqual(
            self.resolver.resolve("./a", "src/b.ts"), "src/a.ts"
        )

    def test_parent_directory_resolves(self):
        self.assertEqual(
            self.resolver.resolve("../dir/util", "src/sub/b.ts"), "src/dir/util.ts"
        )

    def test_index_resolves(self):
        self.assertEqual(
            self.resolver.resolve("./dir", "src/b.ts"), "src/dir/index.ts"
        )

    def test_js_specifier_finds_ts_file(self):
        self.assertEqual(
            self.resolver.resolve("./a.js", "src/b.ts"), "src/a.ts"
        )

    def test_bare_specifier_stays_unresolved(self):
        self.assertIsNone(self.resolver.resolve("react", "src/b.ts"))
        self.assertIsNone(self.resolver.resolve("@scope/pkg", "src/b.ts"))
        self.assertIsNone(self.resolver.resolve("node:path", "src/b.ts"))

    def test_missing_file_stays_unresolved(self):
        self.assertIsNone(self.resolver.resolve("./nope", "src/b.ts"))

    def test_absolute_path_never_resolves(self):
        self.assertIsNone(self.resolver.resolve("/etc/passwd", "src/b.ts"))


class ExtractorTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)

    def _extract(self, relative: str, content: str, language: str = "typescript"):
        _write(self.root, relative, content)
        extractor = TypeScriptImportExtractor(self.root)
        return extractor.extract(_source(self.root, relative, language))

    def test_import_from_resolves(self):
        _write(self.root, "src/b.ts", "export const b = 1;\n")
        result = self._extract("src/a.ts", 'import { b } from "./b";\n')
        self.assertTrue(result.succeeded)
        (edge,) = result.module.imports
        self.assertEqual(edge.target, "./b")
        self.assertEqual(edge.resolved, "src/b.ts")
        self.assertEqual(edge.line, 1)
        self.assertEqual(edge.language, "typescript")
        self.assertEqual(result.module.language, "typescript")

    def test_external_imports_are_counted_unresolved(self):
        result = self._extract(
            "src/a.ts",
            'import React from "react";\nimport path from "node:path";\n',
        )
        self.assertTrue(result.succeeded)
        self.assertEqual(len(result.module.imports), 2)
        self.assertTrue(
            all(edge.resolved is None for edge in result.module.imports)
        )

    def test_require_and_dynamic_import(self):
        _write(self.root, "src/b.ts", "export const b = 1;\n")
        result = self._extract(
            "src/a.ts",
            'const b = require("./b");\nconst c = await import("./missing");\n',
        )
        targets = {e.target: e.resolved for e in result.module.imports}
        self.assertEqual(targets["./b"], "src/b.ts")
        self.assertIsNone(targets["./missing"])

    def test_comments_do_not_produce_edges(self):
        result = self._extract(
            "src/a.ts",
            '// import x from "./gone";\n/* import y from "./gone"; */\nconst x = 1;\n',
        )
        self.assertTrue(result.succeeded)
        self.assertEqual(result.module.imports, ())

    def test_javascript_language_flows_through(self):
        _write(self.root, "src/b.js", "export const b = 1;\n")
        result = self._extract(
            "src/a.js", 'import { b } from "./b.js";\n', language="javascript"
        )
        self.assertEqual(result.module.language, "javascript")
        self.assertEqual(result.module.imports[0].language, "javascript")
        self.assertEqual(result.module.imports[0].resolved, "src/b.js")

    def test_oversized_file_warns(self):
        _write(self.root, "src/a.ts", "const x = 1;\n")
        extractor = TypeScriptImportExtractor(self.root, max_file_bytes=4)
        result = extractor.extract(_source(self.root, "src/a.ts"))
        self.assertFalse(result.succeeded)
        self.assertEqual(len(result.warnings), 1)

    def test_unreadable_file_warns(self):
        extractor = TypeScriptImportExtractor(self.root)
        source = SourceFile(path="src/gone.ts", language="typescript", size_bytes=1)
        result = extractor.extract(source)
        self.assertFalse(result.succeeded)
        self.assertIn("unreadable", result.warnings[0].reason)


class RegistryDispatchTests(unittest.TestCase):
    def test_python_and_typescript_share_one_code_model(self):
        from archguard.application.check import check_repository
        from archguard.config import ArchguardConfig
        from archguard.domain.builtin_rules import builtin_policy
        from archguard.infrastructure.composition import (
            default_evaluators,
            default_extractors,
            default_reader,
        )

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "pkg").mkdir()
            (root / "pkg" / "a.py").write_text("from pkg import b\n")
            (root / "pkg" / "b.py").write_text("x = 1\n")
            (root / "web").mkdir()
            (root / "web" / "app.ts").write_text('import { u } from "./util";\n')
            (root / "web" / "util.ts").write_text("export const u = 1;\n")
            config = ArchguardConfig(project_name="mixed")
            report = check_repository(
                root,
                config=config,
                policy=builtin_policy(),
                reader=default_reader(config),
                extractors=default_extractors(root),
                evaluators=default_evaluators(),
            )
        modules = report.code_model.modules
        self.assertEqual(
            {m.language for m in modules.values()}, {"python", "typescript"}
        )
        python_edges = modules["pkg/a.py"].imports
        self.assertEqual(python_edges[0].resolved, "pkg/b.py")
        self.assertEqual(python_edges[0].language, "python")
        ts_edges = modules["web/app.ts"].imports
        self.assertEqual(ts_edges[0].resolved, "web/util.ts")
        self.assertEqual(ts_edges[0].language, "typescript")


if __name__ == "__main__":
    unittest.main()
