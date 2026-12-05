"""Shared fixture builders for the JSON-contract golden tests.

The fixtures are created in a temporary directory so they never depend on the
working tree. Only two values are normalized before comparison: the absolute
repository root and the engine version. Extraction-warning text is also
normalized because Python's ``SyntaxError`` message differs between versions;
the contract test asserts the warning shape and count, and the extractor tests
assert the reason.
"""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
from pathlib import Path

from archguard.cli import main

GOLDEN_DIR = Path(__file__).resolve().parent / "golden"

FIXTURES = (
    "check_clean",
    "check_layer_violation",
    "check_cycle",
    "check_no_topology",
    "check_syntax_warning",
)


def _write(root: Path, rel: str, content: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _write_config(
    root: Path,
    project: str,
    layers: tuple[tuple[str, list[str]], ...] = (),
) -> None:
    lines = [
        "[project]",
        f'name = "{project}"',
        "",
        "[analysis]",
        "exclude = []",
    ]
    if layers:
        lines.extend(["", "[architecture.layers]"])
        for name, prefixes in layers:
            rendered = ", ".join(f'"{prefix}"' for prefix in prefixes)
            lines.append(f"{name} = [{rendered}]")
    _write(root, "archguard.toml", "\n".join(lines) + "\n")


def build_fixture(name: str, root: Path) -> None:
    """Create the repository for ``name`` under ``root``."""
    if name == "check_clean":
        _write_config(root, "clean", (("app", ["app"]),))
        _write(root, "app/service.py", "from app import helpers\n")
        _write(root, "app/helpers.py", "VALUE = 1\n")
    elif name == "check_layer_violation":
        _write_config(
            root,
            "violation",
            (("ui", ["src/ui"]), ("domain", ["src/domain"])),
        )
        _write(root, "src/domain/order.py", "from src.ui import views\n")
        _write(root, "src/ui/views.py", "VALUE = 1\n")
    elif name == "check_cycle":
        _write_config(root, "cycle")
        _write(root, "a.py", "from b import value\n")
        _write(root, "b.py", "from a import value\n")
    elif name == "check_no_topology":
        _write_config(root, "no-topology")
        _write(root, "a.py", "VALUE = 1\n")
    elif name == "check_syntax_warning":
        _write_config(root, "syntax-warning")
        _write(root, "broken.py", "def :\n")
        _write(root, "ok.py", "VALUE = 1\n")
    else:  # pragma: no cover - defensive
        raise ValueError(f"unknown fixture: {name}")


def check_payload(root: Path) -> dict:
    """Run the CLI check and return its parsed JSON payload."""
    stdout = io.StringIO()
    with contextlib.redirect_stdout(stdout):
        code = main(["check", str(root), "--format", "json"])
    text = stdout.getvalue()
    if not text:
        raise AssertionError(f"check produced no JSON (exit {code})")
    return json.loads(text)


def normalize(payload: dict) -> dict:
    payload["repository"]["root"] = "<ROOT>"
    payload["engine"]["version"] = "<VERSION>"
    for warning in payload["coverage"]["extraction_warnings"]:
        warning["reason"] = "<REASON>"
    return payload


def golden_payload(name: str, root: Path) -> dict:
    return normalize(check_payload(root))


def golden_text(payload: dict) -> str:
    return json.dumps(payload, indent=2, sort_keys=True) + "\n"


def generate_goldens() -> None:
    """Regenerate every golden file from the fixtures (maintenance helper)."""
    GOLDEN_DIR.mkdir(parents=True, exist_ok=True)
    for name in FIXTURES:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build_fixture(name, root)
            payload = golden_payload(name, root)
        (GOLDEN_DIR / f"{name}.json").write_text(
            golden_text(payload), encoding="utf-8", newline="\n"
        )


if __name__ == "__main__":  # pragma: no cover - manual regeneration
    generate_goldens()
