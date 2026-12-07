"""Harness detection from config directories and PATH."""

from __future__ import annotations

import shutil
from pathlib import Path

HARNESSES = ("claude-code", "opencode", "generic")


def detect_harnesses(
    home: Path, which=shutil.which
) -> list[str]:
    """Return harnesses with evidence of local use, in stable order."""
    found: list[str] = []
    if (home / ".claude").exists() or which("claude"):
        found.append("claude-code")
    if (home / ".config" / "opencode").exists() or which("opencode"):
        found.append("opencode")
    return found


def resolve_harnesses(
    requested: list[str], home: Path, scope: str
) -> list[str]:
    """Expand ``auto`` and validate harness/scope combinations."""
    resolved: list[str] = []
    for name in requested:
        if name == "auto":
            candidates = detect_harnesses(home) + ["generic"]
        elif name in HARNESSES:
            candidates = [name]
        else:
            raise ValueError(f"unknown harness: {name}")
        for candidate in candidates:
            if scope == "user" and candidate == "generic":
                continue
            if candidate not in resolved:
                resolved.append(candidate)
    if not resolved:
        raise ValueError("no harness selected")
    return resolved
