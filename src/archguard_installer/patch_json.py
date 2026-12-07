"""Idempotent JSON merging for MCP client configuration.

Only the ArchGuard key is touched. Existing keys keep their order and values,
and a file with comments is refused rather than rewritten.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .errors import InstallerError


@dataclass(frozen=True)
class PatchResult:
    path: Path
    changed: bool
    created: bool = False
    backup: Path | None = None


def _has_comments(text: str) -> bool:
    in_string = False
    escaped = False
    index = 0
    while index < len(text):
        char = text[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
        elif char == '"':
            in_string = True
        elif char == "/" and index + 1 < len(text) and text[index + 1] in "/*":
            return True
        index += 1
    return False


def _parse(path: Path, text: str) -> dict[str, Any]:
    if _has_comments(text):
        raise InstallerError(
            "jsonc",
            f"{path} contains comments; refusing to rewrite it. "
            "Use the harness's own mcp add command instead.",
        )
    try:
        data = json.loads(text)
    except ValueError as exc:
        raise InstallerError("invalid_json", f"{path} is not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise InstallerError("invalid_json", f"{path} must contain a JSON object")
    return data


def get_key(data: dict[str, Any], key_path: list[str]) -> Any:
    current: Any = data
    for key in key_path:
        if not isinstance(current, dict) or key not in current:
            return None
        current = current[key]
    return current


def set_key(data: dict[str, Any], key_path: list[str], value: Any) -> None:
    current = data
    for key in key_path[:-1]:
        child = current.get(key)
        if not isinstance(child, dict):
            child = {}
            current[key] = child
        current = child
    current[key_path[-1]] = value


def delete_key(data: dict[str, Any], key_path: list[str]) -> bool:
    current: Any = data
    for key in key_path[:-1]:
        if not isinstance(current, dict) or key not in current:
            return False
        current = current[key]
    if not isinstance(current, dict) or key_path[-1] not in current:
        return False
    del current[key_path[-1]]
    return True


def _write(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def merge_key(
    path: Path,
    key_path: list[str],
    value: Any,
    *,
    dry_run: bool = False,
) -> PatchResult:
    """Set ``key_path`` to ``value``, preserving every other key."""
    created = not path.exists()
    data: dict[str, Any] = {}
    if not created:
        data = _parse(path, path.read_text(encoding="utf-8"))
    if get_key(data, key_path) == value:
        return PatchResult(path=path, changed=False, created=False)

    set_key(data, key_path, value)
    if dry_run:
        return PatchResult(path=path, changed=True, created=created)

    backup = None
    if not created:
        backup = path.with_name(path.name + ".archguard.bak")
        if not backup.exists():
            backup.write_bytes(path.read_bytes())
    _write(path, data)
    return PatchResult(path=path, changed=True, created=created, backup=backup)


def remove_key(
    path: Path, key_path: list[str], *, dry_run: bool = False
) -> PatchResult:
    """Remove ``key_path`` when the file and key exist."""
    if not path.exists():
        return PatchResult(path=path, changed=False)
    data = _parse(path, path.read_text(encoding="utf-8"))
    if not delete_key(data, key_path):
        return PatchResult(path=path, changed=False)
    if dry_run:
        return PatchResult(path=path, changed=True)
    _write(path, data)
    return PatchResult(path=path, changed=True)
