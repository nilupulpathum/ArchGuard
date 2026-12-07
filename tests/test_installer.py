"""Tests for the installer, using explicit home and project roots."""

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from archguard_installer.cli import (
    apply_plan,
    build_plan,
    main,
    skill_dir,
    uninstall,
)
from archguard_installer.errors import InstallerError
from archguard_installer.manifest import manifest_path


class InstallerCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        base = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        self.home = base / "home"
        self.root = base / "project"
        self.home.mkdir()
        self.root.mkdir()

    def install(self, harnesses, scope="project", dry_run=False):
        plan = build_plan(harnesses, scope, self.home, self.root)
        return apply_plan(plan, scope, self.home, self.root, dry_run=dry_run)


class FreshInstallTests(InstallerCase):
    def test_claude_project_installs_skill_and_mcp_config(self):
        results = self.install(["claude-code"])
        self.assertTrue(any(r.status == "created" for r in results))
        skill = skill_dir("claude-code", "project", self.home, self.root)
        self.assertIsNotNone(skill)
        self.assertTrue((skill / "SKILL.md").is_file())
        self.assertTrue((skill / "reference" / "workflows.md").is_file())
        config = json.loads((self.root / ".mcp.json").read_text(encoding="utf-8"))
        self.assertEqual(config["mcpServers"]["archguard"], {"command": "archguard-mcp"})
        self.assertTrue(manifest_path("project", self.home, self.root).is_file())

    def test_opencode_project_uses_native_paths_and_schema(self):
        self.install(["opencode"])
        skill = self.root / ".opencode" / "skills" / "archguard"
        self.assertTrue((skill / "SKILL.md").is_file())
        config = json.loads((self.root / "opencode.json").read_text(encoding="utf-8"))
        server = config["mcp"]["servers"]["archguard"]
        self.assertEqual(server["type"], "local")
        self.assertEqual(server["command"], ["archguard-mcp"])
        self.assertNotIn("enabled", server)

    def test_reinstall_is_byte_identical_and_idempotent(self):
        (self.root / ".mcp.json").write_text("{}\n", encoding="utf-8")
        self.install(["claude-code"])
        config_path = self.root / ".mcp.json"
        skill_path = self.root / ".claude" / "skills" / "archguard" / "SKILL.md"
        before = (config_path.read_bytes(), skill_path.read_bytes())
        backup = self.root / ".mcp.json.archguard.bak"
        self.assertTrue(backup.is_file())
        backup_before = backup.read_bytes()

        results = self.install(["claude-code"])
        self.assertTrue(all(r.status == "unchanged" for r in results))
        self.assertEqual(
            (config_path.read_bytes(), skill_path.read_bytes()), before
        )
        self.assertEqual(backup.read_bytes(), backup_before)

    def test_existing_config_keys_are_preserved(self):
        config_path = self.root / ".mcp.json"
        config_path.write_text(
            json.dumps({"mcpServers": {"other": {"command": "x"}}, "theme": "dark"}),
            encoding="utf-8",
        )
        self.install(["claude-code"])
        config = json.loads(config_path.read_text(encoding="utf-8"))
        self.assertEqual(config["mcpServers"]["other"], {"command": "x"})
        self.assertEqual(config["theme"], "dark")
        self.assertIn("archguard", config["mcpServers"])

    def test_dry_run_writes_nothing(self):
        results = self.install(["claude-code"], dry_run=True)
        self.assertTrue(results)
        self.assertFalse((self.root / ".mcp.json").exists())
        self.assertFalse((self.root / ".claude").exists())
        self.assertFalse(manifest_path("project", self.home, self.root).exists())

    def test_user_scope_uses_home_manifest(self):
        self.install(["claude-code"], scope="user")
        self.assertTrue((self.home / ".claude" / "skills" / "archguard" / "SKILL.md").is_file())
        self.assertTrue(manifest_path("user", self.home, self.root).is_file())
        self.assertFalse((self.root / ".claude").exists())


class AgentsBlockTests(InstallerCase):
    def test_block_is_added_and_replaced_once(self):
        agents = self.root / "AGENTS.md"
        agents.write_text("# Project rules\n\nKeep this line.\n", encoding="utf-8")
        self.install(["generic"])
        text = agents.read_text(encoding="utf-8")
        self.assertIn("Keep this line.", text)
        self.assertEqual(text.count("<!-- archguard:start -->"), 1)

        self.install(["generic"])
        text_again = agents.read_text(encoding="utf-8")
        self.assertEqual(text, text_again)
        self.assertEqual(text_again.count("<!-- archguard:start -->"), 1)

    def test_modified_block_is_still_replaced(self):
        agents = self.root / "AGENTS.md"
        self.install(["generic"])
        text = agents.read_text(encoding="utf-8")
        modified = text.replace("Use ArchGuard", "Use ArchGuard now")
        agents.write_text(modified, encoding="utf-8")
        self.install(["generic"])
        self.assertIn("Use ArchGuard for", agents.read_text(encoding="utf-8"))

    def test_uninstall_preserves_outside_content(self):
        agents = self.root / "AGENTS.md"
        agents.write_text("# Keep me\n", encoding="utf-8")
        self.install(["generic"])
        uninstall("project", self.home, self.root)
        text = agents.read_text(encoding="utf-8")
        self.assertIn("# Keep me", text)
        self.assertNotIn("<!-- archguard:start -->", text)


class FailureTests(InstallerCase):
    def test_invalid_json_aborts_before_writing(self):
        (self.root / ".mcp.json").write_text("{not json", encoding="utf-8")
        with self.assertRaises(InstallerError) as ctx:
            self.install(["claude-code"])
        self.assertEqual(ctx.exception.code, "invalid_json")
        self.assertFalse((self.root / ".claude").exists())

    def test_jsonc_is_refused(self):
        path = self.root / ".mcp.json"
        original = '{\n  // comment\n  "mcpServers": {}\n}\n'
        path.write_text(original, encoding="utf-8")
        with self.assertRaises(InstallerError) as ctx:
            self.install(["claude-code"])
        self.assertEqual(ctx.exception.code, "jsonc")
        self.assertEqual(path.read_text(encoding="utf-8"), original)

    def test_opencode_invalid_json_is_never_overwritten(self):
        path = self.root / "opencode.json"
        original = "{oops"
        path.write_text(original, encoding="utf-8")
        with self.assertRaises(InstallerError) as ctx:
            self.install(["opencode"])
        self.assertEqual(ctx.exception.code, "invalid_json")
        self.assertEqual(path.read_text(encoding="utf-8"), original)
        self.assertFalse((self.root / ".opencode").exists())

    def test_malformed_agents_markers_abort(self):
        (self.root / "AGENTS.md").write_text(
            "<!-- archguard:start -->\nno end marker\n", encoding="utf-8"
        )
        with self.assertRaises(InstallerError):
            self.install(["generic"])


class UninstallTests(InstallerCase):
    def test_uninstall_removes_only_owned_content(self):
        agents = self.root / "AGENTS.md"
        agents.write_text("# Keep\n", encoding="utf-8")
        self.install(["claude-code", "generic"])
        unrelated = self.root / ".claude" / "skills" / "archguard" / "notes.txt"
        unrelated.write_text("user file\n", encoding="utf-8")

        results = uninstall("project", self.home, self.root)
        statuses = {result.status for result in results}
        self.assertIn("removed", statuses)
        self.assertFalse((self.root / ".claude" / "skills" / "archguard" / "SKILL.md").exists())
        self.assertTrue(unrelated.is_file())
        config = json.loads((self.root / ".mcp.json").read_text(encoding="utf-8"))
        self.assertNotIn("archguard", config.get("mcpServers", {}))
        self.assertIn("# Keep", agents.read_text(encoding="utf-8"))
        self.assertNotIn("<!-- archguard:start -->", agents.read_text(encoding="utf-8"))

    def test_modified_file_is_left_in_place(self):
        self.install(["claude-code"])
        skill = self.root / ".claude" / "skills" / "archguard" / "SKILL.md"
        skill.write_text("user changed this\n", encoding="utf-8")
        results = uninstall("project", self.home, self.root)
        self.assertTrue(any(result.status == "modified" for result in results))
        self.assertEqual(skill.read_text(encoding="utf-8"), "user changed this\n")

    def test_uninstall_without_manifest_is_a_noop(self):
        self.assertEqual(uninstall("project", self.home, self.root), [])


class CliTests(InstallerCase):
    def _run(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def test_dry_run_json_lists_actions(self):
        code, out, _ = self._run(
            "--harness", "generic", "--scope", "project",
            "--project-root", str(self.root), "--dry-run", "--json",
        )
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertTrue(payload["dry_run"])
        self.assertEqual(payload["results"][0]["kind"], "agents-block")

    def test_non_tty_without_yes_is_refused(self):
        with patch("archguard_installer.cli.sys.stdin", io.StringIO()):
            code, _, err = self._run(
                "--harness", "generic", "--scope", "project",
                "--project-root", str(self.root),
            )
        self.assertEqual(code, 2)
        self.assertIn("--yes", err)

    def test_yes_installs(self):
        code, _, _ = self._run(
            "--harness", "generic", "--scope", "project",
            "--project-root", str(self.root), "--yes",
        )
        self.assertEqual(code, 0)
        self.assertTrue((self.root / "AGENTS.md").is_file())

    def test_warns_when_server_binary_missing_from_path(self):
        out, err = io.StringIO(), io.StringIO()
        with patch("shutil.which", return_value=None):
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = main(
                    ["--harness", "opencode", "--scope", "project",
                     "--project-root", str(self.root), "--yes"]
                )
        self.assertEqual(code, 0)
        self.assertIn("archguard-mcp was not found on PATH", err.getvalue())

    def test_no_warning_when_server_reachable(self):
        out, err = io.StringIO(), io.StringIO()
        with patch("shutil.which", return_value="/usr/bin/archguard-mcp"):
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = main(
                    ["--harness", "opencode", "--scope", "project",
                     "--project-root", str(self.root), "--yes"]
                )
        self.assertEqual(code, 0)
        self.assertNotIn("not found on PATH", err.getvalue())


if __name__ == "__main__":
    unittest.main()
