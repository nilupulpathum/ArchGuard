"""CLI tests for ``archguard check``."""

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from archguard.application.check import CheckReport
from archguard.cli import main
from archguard.config import ArchguardConfig
from archguard.domain.code_model import CodeModel
from archguard.domain.findings import (
    Finding,
    Location,
    RuleOutcome,
    RuleStatus,
    RuleSeverity,
)
from archguard.domain.gate import evaluate_gate
from archguard.domain.repository import RepositoryModel, SourceFile
from archguard.domain.rules import (
    ArchitectureRule,
    Policy,
    RuleCategory,
)


def _run_cli(*argv):
    stdout, stderr = io.StringIO(), io.StringIO()
    code = 2
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        try:
            code = main(list(argv))
        except SystemExit as exc:
            code = int(exc.code or 0)
    return code, stdout.getvalue(), stderr.getvalue()


def _make_violation_repo(root):
    (root / "src" / "domain").mkdir(parents=True)
    (root / "src" / "ui").mkdir(parents=True)
    (root / "src" / "domain" / "order.py").write_text("from src.ui import views\n")
    (root / "src" / "ui" / "views.py").write_text("x = 1\n")
    (root / "archguard.toml").write_text(
        '[project]\nname = "v"\n\n[architecture.layers]\nui = ["src/ui"]\ndomain = ["src/domain"]\n'
    )


def _make_clean_repo(root):
    (root / "a.py").write_text("x = 1\n")


class CheckCliTests(unittest.TestCase):
    def test_check_violation_exit_1(self):
        with tempfile.TemporaryDirectory() as tmp:
            _make_violation_repo(Path(tmp))
            code, out, _ = _run_cli("check", tmp)
        self.assertEqual(code, 1)
        self.assertIn("VIOLATE", out)
        self.assertIn("domain layer depends on the ui layer", out)

    def test_check_clean_exit_0(self):
        with tempfile.TemporaryDirectory() as tmp:
            _make_clean_repo(Path(tmp))
            code, out, _ = _run_cli("check", tmp)
        self.assertEqual(code, 0)
        self.assertIn("No architecture layer topology configured.", out)
        self.assertIn("Result: PASS", out)

    def test_check_json_shape(self):
        with tempfile.TemporaryDirectory() as tmp:
            _make_violation_repo(Path(tmp))
            code, out, _ = _run_cli("check", tmp, "--format", "json")
        self.assertEqual(code, 1)
        payload = json.loads(out)
        for key in ("project", "policy", "gate", "stats", "outcomes"):
            self.assertIn(key, payload)
        self.assertEqual(payload["gate"]["result"], "FAIL")
        self.assertTrue(payload["outcomes"])

    def test_check_missing_dir_exit_2(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, _, err = _run_cli("check", str(Path(tmp) / "missing"))
        self.assertEqual(code, 2)
        self.assertIn("not a directory", err)

    def test_check_invalid_config_exit_2(self):
        with tempfile.TemporaryDirectory() as tmp:
            _make_clean_repo(Path(tmp))
            (Path(tmp) / "archguard.toml").write_text("[project\n")
            code, _, err = _run_cli("check", tmp)
        self.assertEqual(code, 2)
        self.assertIn("error", err.lower())

    def test_check_honors_policy_rules_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rules_dir = root / "archguard-rules"
            rules_dir.mkdir()
            (rules_dir / "custom.toml").write_text(
                'id = "CUSTOM-1"\ntitle = "Custom"\ndescription = "d"\n'
                'category = "architecture"\nseverity = "error"\n',
                encoding="utf-8",
            )
            (root / "a.py").write_text("VALUE = 1\n", encoding="utf-8")
            (root / "archguard.toml").write_text(
                '[project]\nname = "custom"\n\n'
                '[policy]\nrules_dir = "archguard-rules"\n',
                encoding="utf-8",
            )
            code, out, _ = _run_cli("check", tmp, "--format", "json")
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertEqual(
            [outcome["rule_id"] for outcome in payload["outcomes"]],
            ["CUSTOM-1"],
        )
        self.assertEqual(payload["policy"]["name"], "default")

    def test_check_evaluator_error_exit_3(self):
        error_outcome = RuleOutcome(
            rule=ArchitectureRule(id="R1", title="t", description="d", category=RuleCategory.ARCHITECTURE),
            status=RuleStatus.ERROR,
            detail="kaboom",
        )
        fake_report = CheckReport(
            config=ArchguardConfig(),
            repository=RepositoryModel(root="/tmp", files=[SourceFile(path="a.py", language="python", size_bytes=1)]),
            policy=Policy(name="t", rules=[]),
            code_model=CodeModel(repository=RepositoryModel(root="/tmp", files=[])),
            outcomes=(error_outcome,),
            gate=evaluate_gate([error_outcome]),
        )
        with tempfile.TemporaryDirectory() as tmp:
            _make_clean_repo(Path(tmp))
            with patch("archguard.cli.check_repository", return_value=fake_report):
                code, out, err = _run_cli("check", tmp)
        self.assertEqual(code, 3)
        self.assertIn("kaboom", out)

    def test_fail_on_warning(self):
        rule = ArchitectureRule(
            id="R1", title="t", description="d",
            category=RuleCategory.ARCHITECTURE, severity=RuleSeverity.WARNING,
        )
        outcome = RuleOutcome(
            rule=rule,
            status=RuleStatus.VIOLATED,
            findings=(
                Finding(
                    rule_id="R1", severity=RuleSeverity.WARNING,
                    location=Location(path="a.py", line=1),
                    message="m", evidence="e",
                ),
            ),
        )

        def fake_check(repo_root, *, config, fail_on=None, **kwargs):
            return CheckReport(
                config=config,
                repository=RepositoryModel(root="/tmp", files=[]),
                policy=Policy(name="t", rules=[rule]),
                code_model=CodeModel(repository=RepositoryModel(root="/tmp", files=[])),
                outcomes=(outcome,),
                gate=evaluate_gate([outcome], fail_on=fail_on),
            )

        with patch("archguard.cli.check_repository", side_effect=fake_check):
            code_warn, _, _ = _run_cli("check", "/tmp", "--fail-on", "warning")
            code_err, _, _ = _run_cli("check", "/tmp", "--fail-on", "error")
        self.assertEqual(code_warn, 1)
        self.assertEqual(code_err, 0)

    def test_check_unknown_fail_on_exit_2(self):
        code, _, err = _run_cli("check", "/tmp", "--fail-on", "bogus")
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
