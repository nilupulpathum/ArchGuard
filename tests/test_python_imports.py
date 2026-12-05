"""Tests for the Python import extractor."""

import tempfile
import unittest
from pathlib import Path

from archguard.domain.repository import SourceFile
from archguard.infrastructure.extractors.python_imports import (
    ExtractionWarning,
    PythonImportExtractor,
    RepositoryExtraction,
    extract_repository,
)


def _write(root: Path, rel: str, content: str) -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def _source_file(root: Path, rel: str) -> SourceFile:
    full = root / rel
    return SourceFile(
        path=rel,
        language="python",
        size_bytes=full.stat().st_size,
    )


class PythonImportExtractorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def test_absolute_import(self):
        _write(self.tmp, "src/a.py", "import os\nimport src.b\n")
        _write(self.tmp, "src/b.py", "x = 1\n")
        extractor = PythonImportExtractor(self.tmp)
        result = extractor.extract(_source_file(self.tmp, "src/a.py"))
        self.assertTrue(result.succeeded)
        targets = {e.target: e.resolved for e in result.module.imports}
        self.assertEqual(targets["os"], None)  # external
        self.assertEqual(targets["src.b"], "src/b.py")

    def test_from_import(self):
        _write(self.tmp, "pkg/mod.py", "from pkg.sub import thing\n")
        _write(self.tmp, "pkg/sub.py", "x = 1\n")
        extractor = PythonImportExtractor(self.tmp)
        result = extractor.extract(_source_file(self.tmp, "pkg/mod.py"))
        targets = {e.target: e.resolved for e in result.module.imports}
        self.assertEqual(targets["pkg.sub.thing"], "pkg/sub.py")

    def test_relative_import(self):
        _write(self.tmp, "pkg/a.py", "from . import b\nfrom .. import c\n")
        _write(self.tmp, "pkg/b.py", "x = 1\n")
        extractor = PythonImportExtractor(self.tmp)
        result = extractor.extract(_source_file(self.tmp, "pkg/a.py"))
        resolved = [e.resolved for e in result.module.imports]
        self.assertIn("pkg/b.py", resolved)

    def test_multiple_imports_one_statement(self):
        _write(self.tmp, "a.py", "import os, sys\n")
        extractor = PythonImportExtractor(self.tmp)
        result = extractor.extract(_source_file(self.tmp, "a.py"))
        targets = [e.target for e in result.module.imports]
        self.assertEqual(targets, ["os", "sys"])

    def test_external_import_unresolved(self):
        _write(self.tmp, "a.py", "import some_external_package\n")
        extractor = PythonImportExtractor(self.tmp)
        result = extractor.extract(_source_file(self.tmp, "a.py"))
        self.assertIsNone(result.module.imports[0].resolved)

    def test_ambiguous_import_unresolved(self):
        # "utils" could match utils.py or utils/__init__.py; neither exists.
        _write(self.tmp, "a.py", "import utils\n")
        extractor = PythonImportExtractor(self.tmp)
        result = extractor.extract(_source_file(self.tmp, "a.py"))
        self.assertIsNone(result.module.imports[0].resolved)

    def test_syntax_error_does_not_crash(self):
        _write(self.tmp, "broken.py", "def :\n")
        extractor = PythonImportExtractor(self.tmp)
        result = extractor.extract(_source_file(self.tmp, "broken.py"))
        self.assertFalse(result.succeeded)
        self.assertGreater(len(result.warnings), 0)
        self.assertIn("syntax error", result.warnings[0].reason)

    def test_unreadable_file_does_not_crash(self):
        extractor = PythonImportExtractor(self.tmp)
        result = extractor.extract(
            SourceFile(path="missing.py", language="python", size_bytes=0)
        )
        self.assertFalse(result.succeeded)
        self.assertGreater(len(result.warnings), 0)
        self.assertIn("unreadable", result.warnings[0].reason)

    def test_oversized_file_is_skipped_with_warning(self):
        _write(self.tmp, "big.py", "x = 1\n")
        extractor = PythonImportExtractor(self.tmp, max_file_bytes=4)
        result = extractor.extract(
            SourceFile(path="big.py", language="python", size_bytes=5)
        )
        self.assertFalse(result.succeeded)
        self.assertIn("file too large", result.warnings[0].reason)

    def test_file_at_size_limit_is_processed(self):
        _write(self.tmp, "ok.py", "x = 1\n")
        extractor = PythonImportExtractor(self.tmp, max_file_bytes=4)
        result = extractor.extract(
            SourceFile(path="ok.py", language="python", size_bytes=4)
        )
        self.assertTrue(result.succeeded)

    def test_line_numbers_recorded(self):
        _write(self.tmp, "a.py", "\nimport os\nimport sys\n")
        extractor = PythonImportExtractor(self.tmp)
        result = extractor.extract(_source_file(self.tmp, "a.py"))
        lines = [e.line for e in result.module.imports]
        self.assertEqual(lines, [2, 3])

    def test_dynamic_import_not_guessed(self):
        # importlib.import_module is dynamic; no static edge should be invented.
        _write(self.tmp, "a.py", "import importlib\nx = importlib.import_module('mod')\n")
        extractor = PythonImportExtractor(self.tmp)
        result = extractor.extract(_source_file(self.tmp, "a.py"))
        targets = [e.target for e in result.module.imports]
        self.assertEqual(targets, ["importlib"])


class ExtractRepositoryTests(unittest.TestCase):
    def test_sorted_and_deterministic(self):
        root = Path(tempfile.mkdtemp())
        _write(root, "z.py", "import os\n")
        _write(root, "a.py", "import sys\n")
        reader = type(
            "R", (), {"files": [SourceFile(path="z.py", language="python", size_bytes=1), SourceFile(path="a.py", language="python", size_bytes=1)]}
        )()
        extractor = PythonImportExtractor(root)
        first = extract_repository(reader, extractor)
        second = extract_repository(reader, extractor)
        self.assertEqual(
            list(first.modules.keys()), sorted(first.modules.keys())
        )
        self.assertEqual(list(first.modules.keys()), list(second.modules.keys()))

    def test_warnings_collected(self):
        root = Path(tempfile.mkdtemp())
        _write(root, "broken.py", "def :\n")
        reader = type(
            "R", (), {"files": [SourceFile(path="broken.py", language="python", size_bytes=1)]}
        )()
        extractor = PythonImportExtractor(root)
        result = extract_repository(reader, extractor)
        self.assertEqual(result.module_count, 0)
        self.assertEqual(result.warning_count, 1)
        self.assertIsInstance(result.warnings[0], ExtractionWarning)


if __name__ == "__main__":
    unittest.main()
