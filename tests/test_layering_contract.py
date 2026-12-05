"""Layering contract: the application layer must not import infrastructure.

The dependency rule is documented in ``docs/ARCHITECTURE.md`` and ADR-007.
This test parses imports rather than grepping text so docstrings and comments
cannot produce false positives or hide a real import.
"""

import ast
import unittest
from pathlib import Path

APPLICATION_ROOT = (
    Path(__file__).resolve().parents[1]
    / "src"
    / "archguard"
    / "application"
)
INFRASTRUCTURE = "infrastructure"


def _is_absolute_infrastructure(module: str | None) -> bool:
    if module is None:
        return False
    return module == f"archguard.{INFRASTRUCTURE}" or module.startswith(
        f"archguard.{INFRASTRUCTURE}."
    )


def _imports_infrastructure(node: ast.AST) -> bool:
    if isinstance(node, ast.Import):
        return any(_is_absolute_infrastructure(alias.name) for alias in node.names)
    if isinstance(node, ast.ImportFrom):
        # ``from ..infrastructure.x import y`` parses as level=2,
        # module="infrastructure.x"; ``from .. import infrastructure`` parses as
        # level=2, module=None, names=["infrastructure"].
        if node.level and node.module:
            if node.module == INFRASTRUCTURE or node.module.startswith(
                f"{INFRASTRUCTURE}."
            ):
                return True
        if node.level and node.module is None:
            return any(alias.name == INFRASTRUCTURE for alias in node.names)
        if node.module == "archguard" and any(
            alias.name == INFRASTRUCTURE for alias in node.names
        ):
            return True
        return _is_absolute_infrastructure(node.module)
    return False


class LayeringContractTests(unittest.TestCase):
    def test_application_does_not_import_infrastructure(self):
        modules = sorted(APPLICATION_ROOT.rglob("*.py"))
        self.assertTrue(modules, "no application modules found")
        violations: list[str] = []
        repo_root = APPLICATION_ROOT.parents[2]
        for path in modules:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if _imports_infrastructure(node):
                    relative = path.relative_to(repo_root).as_posix()
                    violations.append(f"{relative}:{node.lineno}")
        self.assertEqual(
            violations,
            [],
            "application modules must not import infrastructure: "
            + ", ".join(violations),
        )


if __name__ == "__main__":
    unittest.main()
