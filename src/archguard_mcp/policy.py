"""Path policy and operator-controlled limits for the MCP adapter.

The agent chooses which repository to inspect, but the operator decides which
roots are reachable and how large a scan may be. Limits come from environment
variables only, never from tool arguments.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path

from .errors import ToolFailure

DEFAULT_MAX_FILES = 20_000
DEFAULT_MAX_TOTAL_BYTES = 512 * 1024 * 1024
DEFAULT_MAX_FINDINGS = 500


def _env_positive_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        return default
    return value if value > 0 else default


@dataclass(frozen=True)
class Limits:
    """Operator-configured ceilings for one tool call."""

    max_files: int = DEFAULT_MAX_FILES
    max_total_bytes: int = DEFAULT_MAX_TOTAL_BYTES
    max_findings: int = DEFAULT_MAX_FINDINGS

    @classmethod
    def from_env(cls) -> "Limits":
        return cls(
            max_files=_env_positive_int("ARCHGUARD_MAX_FILES", DEFAULT_MAX_FILES),
            max_total_bytes=_env_positive_int(
                "ARCHGUARD_MAX_TOTAL_BYTES", DEFAULT_MAX_TOTAL_BYTES
            ),
            max_findings=_env_positive_int(
                "ARCHGUARD_MAX_FINDINGS", DEFAULT_MAX_FINDINGS
            ),
        )


def allow_any_root() -> bool:
    return os.environ.get("ARCHGUARD_ALLOW_ANY_ROOT") == "1"


def configured_allowed_roots() -> tuple[Path, ...]:
    """Return the operator's allowed roots, resolved and deduplicated."""
    raw = os.environ.get("ARCHGUARD_ALLOWED_ROOTS", "")
    entries = [entry for entry in raw.split(os.pathsep) if entry.strip()]
    if not entries:
        entries = [os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd(), os.getcwd()]

    roots: list[Path] = []
    for entry in entries:
        try:
            roots.append(Path(entry).expanduser().resolve(strict=True))
        except (OSError, RuntimeError):
            continue
    return tuple(dict.fromkeys(roots))


def resolve_root(
    root: str, extra_roots: tuple[Path, ...] = ()
) -> Path:
    """Resolve and validate a tool-supplied repository root.

    Rejects missing paths, files, the filesystem root, and directories outside
    the allowlist. ``ARCHGUARD_ALLOW_ANY_ROOT=1`` is the explicit operator
    escape hatch and is logged to stderr.
    """
    if not isinstance(root, str) or not root.strip():
        raise ToolFailure(
            "invalid_argument", "root must be a non-empty string", {"root": root}
        )

    try:
        resolved = Path(root).expanduser().resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise ToolFailure(
            "not_a_directory",
            f"root does not exist or cannot be resolved: {root}",
            {"root": root, "reason": str(exc)},
        ) from exc

    if not resolved.is_dir():
        raise ToolFailure(
            "not_a_directory", f"root is not a directory: {resolved}", {"root": str(resolved)}
        )

    if resolved == Path(resolved.anchor):
        raise ToolFailure(
            "root_not_allowed",
            "the filesystem root is never an allowed repository root",
            {"root": str(resolved)},
        )

    if allow_any_root():
        print(
            "archguard-mcp: ARCHGUARD_ALLOW_ANY_ROOT=1; "
            f"allowing {resolved}",
            file=sys.stderr,
        )
        return resolved

    allowed = configured_allowed_roots() + tuple(extra_roots)
    if not any(resolved == candidate or candidate in resolved.parents for candidate in allowed):
        raise ToolFailure(
            "root_not_allowed",
            "root is outside the allowed roots",
            {"root": str(resolved), "allowed": [str(item) for item in allowed]},
        )
    return resolved


def enforce_limits(file_count: int, total_bytes: int, limits: Limits) -> None:
    """Refuse an oversized repository before extraction."""
    if file_count > limits.max_files:
        raise ToolFailure(
            "too_large",
            f"repository has {file_count} files, above the limit of {limits.max_files}",
            {"file_count": file_count, "max_files": limits.max_files},
        )
    if total_bytes > limits.max_total_bytes:
        raise ToolFailure(
            "too_large",
            f"repository has {total_bytes} bytes, above the limit of {limits.max_total_bytes}",
            {"total_bytes": total_bytes, "max_total_bytes": limits.max_total_bytes},
        )


def effective_finding_limit(requested: int | None, limits: Limits) -> int:
    """Clamp the caller's ``max_findings`` to the operator ceiling."""
    if requested is None:
        return limits.max_findings
    if not isinstance(requested, int) or isinstance(requested, bool) or requested < 1:
        raise ToolFailure(
            "invalid_argument",
            "max_findings must be a positive integer",
            {"max_findings": requested},
        )
    return min(requested, limits.max_findings)
