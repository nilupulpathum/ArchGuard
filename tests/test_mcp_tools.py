"""Tests for the MCP tool handlers (no SDK required)."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from archguard_mcp.tools import call_tool


def _violation_repo(root: Path) -> None:
    (root / "src" / "domain").mkdir(parents=True)
    (root / "src" / "ui").mkdir(parents=True)
    (root / "src" / "domain" / "order.py").write_text("from src.ui import views\n")
    (root / "src" / "domain" / "billing.py").write_text("from src.ui import views\n")
    (root / "src" / "ui" / "views.py").write_text("x = 1\n")
    (root / "archguard.toml").write_text(
        '[project]\nname = "v"\n\n[architecture.layers]\n'
        'ui = ["src/ui"]\ndomain = ["src/domain"]\n'
    )


def _clean_repo(root: Path) -> None:
    (root / "pkg").mkdir(parents=True)
    (root / "pkg" / "a.py").write_text("x = 1\n")
    (root / "archguard.toml").write_text('[project]\nname = "clean"\n')


class _RepoCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        self.env = patch.dict(
            os.environ,
            {"ARCHGUARD_ALLOWED_ROOTS": self.root.as_posix()},
        )
        self.env.start()
        self.addCleanup(self.env.stop)

    def call(self, name, **arguments):
        return call_tool(name, arguments)


class CheckToolTests(_RepoCase):
    def test_violation_returns_exit_1(self):
        _violation_repo(self.root)
        payload = self.call("check_repository", root=str(self.root))
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["exit_code"], 1)
        self.assertEqual(payload["gate"]["result"], "FAIL")
        self.assertTrue(payload["findings"])
        self.assertEqual(payload["findings"][0]["rule_id"], "ARCH-001")
        self.assertEqual(payload["config"]["source"], "archguard.toml")

    def test_clean_returns_exit_0(self):
        _clean_repo(self.root)
        payload = self.call("check_repository", root=str(self.root))
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["exit_code"], 0)
        self.assertEqual(payload["gate"]["result"], "PASS")
        self.assertEqual(payload["findings"], [])

    def test_compact_payload_has_no_module_list(self):
        _clean_repo(self.root)
        payload = self.call("check_repository", root=str(self.root))
        self.assertNotIn("modules", payload["code_model"])
        self.assertNotIn("directories", payload["repository"])

    def test_truncation_is_explicit(self):
        _violation_repo(self.root)
        payload = self.call(
            "check_repository", root=str(self.root), max_findings=1
        )
        self.assertTrue(payload["truncated"])
        self.assertEqual(payload["stats"]["finding_count"], 2)

    def test_fail_on_threshold(self):
        _violation_repo(self.root)
        payload = self.call(
            "check_repository", root=str(self.root), fail_on="critical"
        )
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["exit_code"], 0)

    def test_invalid_fail_on_is_an_error(self):
        _violation_repo(self.root)
        payload = self.call(
            "check_repository", root=str(self.root), fail_on="nope"
        )
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["error"]["code"], "invalid_argument")

    def test_exit_3_is_relayed_as_ok(self):
        _violation_repo(self.root)

        def boom(rule, model, config):
            raise RuntimeError("evaluator exploded")

        real = __import__(
            "archguard_mcp.tools", fromlist=["default_evaluators"]
        ).default_evaluators

        def broken():
            evaluators = real()
            evaluators["ARCH-001"] = boom
            return evaluators

        with patch("archguard_mcp.tools.default_evaluators", broken):
            payload = self.call("check_repository", root=str(self.root))
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["exit_code"], 3)
        self.assertEqual(payload["gate"]["error_rule_count"], 1)

    def test_repository_is_not_mutated(self):
        _violation_repo(self.root)
        before = {
            path: path.read_bytes()
            for path in sorted(self.root.rglob("*"))
            if path.is_file()
        }
        self.call("check_repository", root=str(self.root))
        after = {
            path: path.read_bytes()
            for path in sorted(self.root.rglob("*"))
            if path.is_file()
        }
        self.assertEqual(before, after)


class ExplainToolTests(_RepoCase):
    def test_explain_found(self):
        _violation_repo(self.root)
        payload = self.call(
            "explain_finding",
            root=str(self.root),
            rule_id="ARCH-001",
            path="src/domain/order.py",
        )
        self.assertTrue(payload["ok"])
        self.assertTrue(payload["found"])
        self.assertEqual(payload["match_count"], 1)
        self.assertEqual(
            payload["matches"][0]["outgoing_edges"][0]["resolved"],
            "src/ui/views.py",
        )

    def test_explain_not_found_is_still_ok(self):
        _violation_repo(self.root)
        payload = self.call(
            "explain_finding",
            root=str(self.root),
            rule_id="ARCH-001",
            path="src/ui/views.py",
        )
        self.assertTrue(payload["ok"])
        self.assertFalse(payload["found"])
        self.assertTrue(payload["available"])


class OtherToolTests(_RepoCase):
    def test_analyze_repository(self):
        _clean_repo(self.root)
        payload = self.call("analyze_repository", root=str(self.root))
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["project"], "clean")
        self.assertIn("repository", payload)
        self.assertIn("policy", payload)

    def test_list_rules(self):
        _clean_repo(self.root)
        payload = self.call("list_rules", root=str(self.root))
        self.assertTrue(payload["ok"])
        self.assertIn("rules", payload)
        self.assertIn("ARCH-001", [rule["id"] for rule in payload["rules"]])

    def test_unknown_tool(self):
        payload = self.call("nope", root=str(self.root))
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["error"]["code"], "invalid_argument")

    def test_unknown_argument(self):
        _clean_repo(self.root)
        payload = self.call("check_repository", root=str(self.root), depth=3)
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["error"]["code"], "invalid_argument")

    def test_missing_argument(self):
        payload = call_tool("check_repository", {})
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["error"]["code"], "invalid_argument")


class PathPolicyTests(_RepoCase):
    def test_root_outside_allowlist_is_rejected(self):
        with tempfile.TemporaryDirectory() as other:
            _clean_repo(Path(other))
            payload = self.call("check_repository", root=other)
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["error"]["code"], "root_not_allowed")

    def test_missing_root(self):
        payload = self.call(
            "check_repository", root=str(self.root / "does-not-exist")
        )
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["error"]["code"], "not_a_directory")

    def test_file_is_not_a_root(self):
        _clean_repo(self.root)
        target = self.root / "pkg" / "a.py"
        payload = self.call("check_repository", root=str(target))
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["error"]["code"], "not_a_directory")

    def test_filesystem_root_is_rejected(self):
        anchor = Path(self.root.anchor)
        payload = self.call("check_repository", root=str(anchor))
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["error"]["code"], "root_not_allowed")

    def test_size_cap(self):
        _violation_repo(self.root)
        with patch.dict(os.environ, {"ARCHGUARD_MAX_FILES": "1"}):
            payload = self.call("check_repository", root=str(self.root))
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["error"]["code"], "too_large")

    def test_findings_cap_from_environment(self):
        _violation_repo(self.root)
        with patch.dict(os.environ, {"ARCHGUARD_MAX_FINDINGS": "1"}):
            payload = self.call(
                "check_repository", root=str(self.root), max_findings=500
            )
        self.assertTrue(payload["ok"])
        self.assertTrue(payload["truncated"])


if __name__ == "__main__":
    unittest.main()
