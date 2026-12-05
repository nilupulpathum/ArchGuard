"""Tests for the analyze use case and the CLI."""

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from archguard.application.analyze import analyze_repository
from archguard.cli import main
from archguard.config import ArchguardConfig
from archguard.infrastructure.composition import default_reader


def _make_repo(root: Path) -> None:
    (root / "pkg").mkdir()
    (root / "pkg" / "a.py").write_text("x = 1\n", encoding="utf-8")


class AnalyzeTests(unittest.TestCase):
    def test_report_summary_shape(self):
        with tempfile.TemporaryDirectory() as tmp:
            _make_repo(Path(tmp))
            config = ArchguardConfig()
            report = analyze_repository(
                tmp, config=config, reader=default_reader(config)
            )
        summary = report.summary()
        self.assertEqual(summary["repository"]["file_count"], 1)
        self.assertEqual(summary["repository"]["languages"], {"python": 1})
        self.assertIn("policy", summary)
        self.assertIn("note", summary)


def _run_cli(*argv: str) -> tuple[int, str, str]:
    stdout, stderr = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        code = main(list(argv))
    return code, stdout.getvalue(), stderr.getvalue()


class CliTests(unittest.TestCase):
    def test_analyze_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            _make_repo(Path(tmp))
            code, out, _ = _run_cli("analyze", tmp)
        self.assertEqual(code, 0)
        self.assertIn("Files: 1", out)
        self.assertIn("python: 1", out)

    def test_analyze_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            _make_repo(Path(tmp))
            code, out, _ = _run_cli("analyze", tmp, "--format", "json")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["repository"]["file_count"], 1)

    def test_analyze_missing_dir_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, _, err = _run_cli("analyze", str(Path(tmp) / "missing"))
        self.assertEqual(code, 2)
        self.assertIn("not a directory", err)

    def test_analyze_uses_config_excludes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _make_repo(root)
            (root / "archguard.toml").write_text(
                '[analysis]\nexclude = ["pkg"]\n', encoding="utf-8"
            )
            code, out, _ = _run_cli("analyze", tmp)
        self.assertEqual(code, 0)
        self.assertIn("Files: 1", out)  # archguard.toml itself is inventoried

    def test_rules_text_lists_builtin_ids(self):
        code, out, _ = _run_cli("rules")
        self.assertEqual(code, 0)
        for rule_id in ("ARCH-001", "SEC-001", "SOLID-001", "CLEAN-001", "MID-001"):
            self.assertIn(rule_id, out)

    def test_rules_from_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "custom.toml").write_text(
                'id = "X-1"\ntitle = "T"\ndescription = "D"\n'
                'category = "architecture"\n',
                encoding="utf-8",
            )
            code, out, _ = _run_cli("rules", "--rules-dir", tmp)
        self.assertEqual(code, 0)
        self.assertIn("X-1", out)

    def test_rules_json_shape(self):
        code, out, _ = _run_cli("rules", "--format", "json")
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertIn("policy", payload)
        self.assertTrue(payload["rules"])


if __name__ == "__main__":
    unittest.main()
