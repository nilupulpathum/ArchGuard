"""Tests for the filesystem repository reader and rule loading."""

import tempfile
import unittest
from pathlib import Path

from archguard.domain.rules import RuleDefinitionError
from archguard.infrastructure.builtin_rules import builtin_policy
from archguard.infrastructure.filesystem import (
    FilesystemRepositoryReader,
    detect_language,
)
from archguard.infrastructure.rule_loader import load_rule_file, load_rules_dir


def _make_repo(root: Path) -> None:
    (root / "src" / "app").mkdir(parents=True)
    (root / "src" / "app" / "main.py").write_text("print('hi')\n", encoding="utf-8")
    (root / "src" / "app" / "util.js").write_text("console.log(1)\n", encoding="utf-8")
    (root / "README.md").write_text("# demo\n", encoding="utf-8")
    (root / ".git" / "objects").mkdir(parents=True)
    (root / ".git" / "objects" / "x").write_text("x", encoding="utf-8")
    (root / "node_modules" / "dep").mkdir(parents=True)
    (root / "node_modules" / "dep" / "index.js").write_text("x", encoding="utf-8")


class FilesystemReaderTests(unittest.TestCase):
    def test_inventory_counts_and_languages(self):
        with tempfile.TemporaryDirectory() as tmp:
            _make_repo(Path(tmp))
            model = FilesystemRepositoryReader().read(tmp)
        paths = [f.path for f in model.files]
        self.assertIn("src/app/main.py", paths)
        self.assertIn("src/app/util.js", paths)
        self.assertIn("README.md", paths)
        self.assertNotIn(".git/objects/x", paths)
        self.assertNotIn("node_modules/dep/index.js", paths)
        self.assertEqual(
            model.languages(), {"javascript": 1, "python": 1, "unknown": 1}
        )
        self.assertEqual(model.directories(), ["src/app"])

    def test_user_excludes_are_honored(self):
        with tempfile.TemporaryDirectory() as tmp:
            _make_repo(Path(tmp))
            model = FilesystemRepositoryReader(exclude_paths=["src"]).read(tmp)
        self.assertEqual([f.path for f in model.files], ["README.md"])

    def test_output_is_sorted_and_deterministic(self):
        with tempfile.TemporaryDirectory() as tmp:
            _make_repo(Path(tmp))
            reader = FilesystemRepositoryReader()
            first = [f.path for f in reader.read(tmp).files]
            second = [f.path for f in reader.read(tmp).files]
        self.assertEqual(first, sorted(first))
        self.assertEqual(first, second)

    def test_missing_directory_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(NotADirectoryError):
                FilesystemRepositoryReader().read(Path(tmp) / "nope")

    def test_detect_language_unknown(self):
        self.assertEqual(detect_language("notes.txt"), "unknown")
        self.assertEqual(detect_language("Main.PY"), "python")


class BuiltinPolicyTests(unittest.TestCase):
    def test_builtin_policy_has_security_deterministic_rule(self):
        policy = builtin_policy()
        rule = policy.find("SEC-001")
        self.assertIsNotNone(rule)
        self.assertEqual(rule.evaluation.value, "deterministic")
        self.assertEqual(rule.category.value, "security")


class RuleLoaderTests(unittest.TestCase):
    RULE_TOML = """\
id = "ARCH-099"
title = "Example"
description = "An example file-based rule."
category = "architecture"
severity = "error"
evaluation = "deterministic"
enabled = true
"""

    def test_load_rule_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "rule.toml"
            path.write_text(self.RULE_TOML, encoding="utf-8")
            rule = load_rule_file(path)
        self.assertEqual(rule.id, "ARCH-099")
        self.assertEqual(rule.severity.value, "error")

    def test_load_rules_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "rule.toml"
            path.write_text(self.RULE_TOML, encoding="utf-8")
            policy = load_rules_dir(tmp, policy_name="file-based")
        self.assertEqual(policy.name, "file-based")
        self.assertIsNotNone(policy.find("ARCH-099"))

    def test_invalid_rule_file_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.toml"
            path.write_text('id = "X"\n', encoding="utf-8")
            with self.assertRaises(RuleDefinitionError):
                load_rule_file(path)

    def test_missing_rules_dir_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(RuleDefinitionError):
                load_rules_dir(Path(tmp) / "missing")


if __name__ == "__main__":
    unittest.main()
