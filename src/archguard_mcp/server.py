"""stdio MCP server for ArchGuard.

Run with ``python -m archguard_mcp`` or the ``archguard-mcp`` entry point.
stdout is reserved for JSON-RPC; all diagnostics go to stderr.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

from .errors import ToolFailure
from .schemas import (
    ANALYZE_DESCRIPTION,
    CHECK_DESCRIPTION,
    EXPLAIN_DESCRIPTION,
    RULES_DESCRIPTION,
)
from .tools import call_tool

INSTRUCTIONS = (
    "ArchGuard returns deterministic evidence only. Report findings exactly as "
    "returned. Never infer a finding. Always quote coverage and distinguish "
    "exit 1 (code problem) from exit 3 (tool problem)."
)

INSTALL_HINT = (
    "archguard-mcp requires the optional MCP SDK. "
    'Install it with: pip install "archguard[mcp]"'
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="archguard-mcp",
        description="Expose the deterministic ArchGuard engine over MCP (stdio).",
    )
    parser.add_argument(
        "--allow-root",
        action="append",
        default=[],
        metavar="PATH",
        help="Additional directory the server may analyze (repeatable).",
    )
    parser.add_argument(
        "--transport",
        choices=("stdio",),
        default="stdio",
        help="Transport to serve (only stdio is supported).",
    )
    return parser


def _annotations() -> Any:
    """Return read-only tool annotations when the SDK version supports them."""
    try:
        from mcp.types import ToolAnnotations
    except Exception:  # pragma: no cover - older or missing SDK
        return None
    return ToolAnnotations(
        readOnlyHint=True,
        destructiveHint=False,
        idempotentHint=True,
        openWorldHint=False,
    )


def build_server(extra_roots: tuple[Path, ...] = ()):
    """Build the MCP server. Requires the optional ``mcp`` package."""
    try:  # mcp 2.x
        from mcp.server.mcpserver import MCPServer as ServerClass
    except ImportError:  # pragma: no cover - mcp 1.x
        from mcp.server.fastmcp import FastMCP as ServerClass

    server = ServerClass("archguard", instructions=INSTRUCTIONS)
    annotations = _annotations()

    def _call(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        return call_tool(name, arguments, extra_roots=extra_roots)

    if annotations is not None:
        tool = server.tool
        tool_kwargs: dict[str, Any] = {"annotations": annotations}
    else:  # pragma: no cover - exercised only on old SDKs
        tool = server.tool
        tool_kwargs = {}

    @tool(name="analyze_repository", description=ANALYZE_DESCRIPTION, **tool_kwargs)
    def analyze_repository(root: str) -> dict[str, Any]:
        return _call("analyze_repository", {"root": root})

    @tool(name="list_rules", description=RULES_DESCRIPTION, **tool_kwargs)
    def list_rules(root: str) -> dict[str, Any]:
        return _call("list_rules", {"root": root})

    @tool(name="check_repository", description=CHECK_DESCRIPTION, **tool_kwargs)
    def check_repository(
        root: str, fail_on: str = "error", max_findings: int = 500
    ) -> dict[str, Any]:
        return _call(
            "check_repository",
            {"root": root, "fail_on": fail_on, "max_findings": max_findings},
        )

    @tool(name="explain_finding", description=EXPLAIN_DESCRIPTION, **tool_kwargs)
    def explain_finding(
        root: str, rule_id: str, path: str, line: int | None = None
    ) -> dict[str, Any]:
        return _call(
            "explain_finding",
            {"root": root, "rule_id": rule_id, "path": path, "line": line},
        )

    return server


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        import mcp  # noqa: F401
    except ImportError:
        print(INSTALL_HINT, file=sys.stderr)
        return 2

    try:
        extra_roots = tuple(
            Path(item).expanduser().resolve(strict=True) for item in args.allow_root
        )
    except (OSError, RuntimeError) as exc:
        print(f"error: invalid --allow-root: {exc}", file=sys.stderr)
        return 2

    try:
        server = build_server(extra_roots)
    except ImportError:
        print(INSTALL_HINT, file=sys.stderr)
        return 2
    server.run(transport=args.transport)
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
