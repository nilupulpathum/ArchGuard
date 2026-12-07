"""``archguard-install``: place the skill and MCP config for a harness.

Every write is recorded in a manifest so uninstall can remove only content
ArchGuard created. Files modified by the user are left in place.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from archguard import __version__

from .detect import resolve_harnesses
from .errors import InstallerError
from .manifest import (
    ManifestEntry,
    checksum,
    file_checksum,
    load_manifest,
    manifest_path,
)
from .patch_json import merge_key, remove_key
from .patch_markdown import remove_block, upsert_block
from .resources import adapter_text, skill_files

SKILL_NAME = "archguard"


@dataclass(frozen=True)
class Action:
    harness: str
    kind: str
    path: Path | None
    payload: Any = None
    key_path: tuple[str, ...] = ()
    description: str = ""


@dataclass
class Result:
    action: Action
    status: str
    detail: str = ""


def skill_dir(harness: str, scope: str, home: Path, root: Path) -> Path | None:
    if harness == "claude-code":
        base = home / ".claude" if scope == "user" else root / ".claude"
        return base / "skills" / SKILL_NAME
    if harness == "opencode":
        base = (
            home / ".config" / "opencode"
            if scope == "user"
            else root / ".opencode"
        )
        return base / "skills" / SKILL_NAME
    return None


def build_plan(
    harnesses: list[str], scope: str, home: Path, root: Path
) -> list[Action]:
    plan: list[Action] = []
    for harness in harnesses:
        directory = skill_dir(harness, scope, home, root)
        if directory is not None:
            for relative, data in skill_files():
                plan.append(
                    Action(
                        harness=harness,
                        kind="skill-file",
                        path=directory / relative,
                        payload=data,
                        description=f"skill file {relative}",
                    )
                )

        if harness == "claude-code":
            if scope == "project":
                plan.append(
                    Action(
                        harness,
                        "config-key",
                        root / ".mcp.json",
                        {"command": "archguard-mcp"},
                        ("mcpServers", "archguard"),
                        "MCP server in .mcp.json",
                    )
                )
            else:
                plan.append(
                    Action(
                        harness,
                        "manual",
                        None,
                        "claude mcp add --scope user archguard -- archguard-mcp",
                        description="register the MCP server",
                    )
                )
        elif harness == "opencode":
            if scope == "project":
                plan.append(
                    Action(
                        harness,
                        "config-key",
                        root / "opencode.json",
                        {"type": "local", "command": ["archguard-mcp"]},
                        ("mcp", "servers", "archguard"),
                        "MCP server in opencode.json",
                    )
                )
            else:
                plan.append(
                    Action(
                        harness,
                        "manual",
                        None,
                        "opencode mcp add --global archguard -- archguard-mcp",
                        description="register the MCP server",
                    )
                )
        else:  # generic
            plan.append(
                Action(
                    harness,
                    "agents-block",
                    root / "AGENTS.md",
                    adapter_text("agents-md/AGENTS.snippet.md"),
                    description="ArchGuard block in AGENTS.md",
                )
            )
    return plan


def _preflight(plan: list[Action]) -> None:
    for action in plan:
        if action.kind == "config-key":
            assert action.path is not None
            merge_key(
                action.path, list(action.key_path), action.payload, dry_run=True
            )
        elif action.kind == "agents-block":
            assert action.path is not None
            upsert_block(action.path, action.payload, dry_run=True)


def apply_plan(
    plan: list[Action],
    scope: str,
    home: Path,
    root: Path,
    *,
    dry_run: bool = False,
) -> list[Result]:
    _preflight(plan)
    manifest = load_manifest(manifest_path(scope, home, root), __version__)
    results: list[Result] = []

    for action in plan:
        if action.kind == "manual":
            results.append(Result(action, "manual", str(action.payload)))
            continue
        if action.path is None:
            continue

        if action.kind == "skill-file":
            existing = (
                action.path.read_bytes() if action.path.exists() else None
            )
            if existing == action.payload:
                results.append(Result(action, "unchanged"))
                continue
            status = "updated" if existing is not None else "created"
            if not dry_run:
                action.path.parent.mkdir(parents=True, exist_ok=True)
                action.path.write_bytes(action.payload)
                manifest.upsert(
                    ManifestEntry(
                        str(action.path),
                        "skill-file",
                        checksum(action.payload),
                        __version__,
                    )
                )
            results.append(Result(action, status))
            continue

        if action.kind == "config-key":
            patch = merge_key(
                action.path,
                list(action.key_path),
                action.payload,
                dry_run=dry_run,
            )
            if not patch.changed:
                results.append(Result(action, "unchanged"))
                continue
            status = "created" if patch.created else "updated"
            if not dry_run:
                digest = file_checksum(action.path)
                if digest is not None:
                    manifest.upsert(
                        ManifestEntry(
                            str(action.path),
                            "config-key",
                            digest,
                            __version__,
                            list(action.key_path),
                        )
                    )
            results.append(Result(action, status))
            continue

        if action.kind == "agents-block":
            patch = upsert_block(action.path, action.payload, dry_run=dry_run)
            if not patch.changed:
                results.append(Result(action, "unchanged"))
                continue
            status = "created" if patch.created else "updated"
            if not dry_run:
                digest = file_checksum(action.path)
                if digest is not None:
                    manifest.upsert(
                        ManifestEntry(
                            str(action.path),
                            "agents-block",
                            digest,
                            __version__,
                        )
                    )
            results.append(Result(action, status))

    if not dry_run:
        if manifest.entries:
            manifest.save()
        else:
            manifest.delete_if_empty()
    return results


def uninstall(
    scope: str, home: Path, root: Path, *, dry_run: bool = False
) -> list[Result]:
    manifest = load_manifest(manifest_path(scope, home, root), __version__)
    results: list[Result] = []

    for entry in list(manifest.entries):
        path = Path(entry.path)
        action = Action("", entry.kind, path, description=entry.kind)
        if not path.exists():
            results.append(Result(action, "missing", "already gone"))
            manifest.remove(entry.path, entry.kind)
            continue
        if file_checksum(path) != entry.sha256:
            results.append(
                Result(action, "modified", "left in place; checksum differs")
            )
            continue

        if not dry_run:
            if entry.kind == "skill-file":
                path.unlink()
            elif entry.kind == "config-key":
                remove_key(path, entry.key_path)
            elif entry.kind == "agents-block":
                remove_block(path)
        results.append(Result(action, "removed"))
        manifest.remove(entry.path, entry.kind)

    if not dry_run:
        if manifest.entries:
            manifest.save()
        else:
            manifest.delete_if_empty()
    return results


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="archguard-install",
        description="Install the ArchGuard skill and MCP configuration.",
    )
    parser.add_argument(
        "--harness",
        action="append",
        choices=["auto", "claude-code", "opencode", "generic"],
        default=None,
        help="Target harness (repeatable; default: auto).",
    )
    parser.add_argument(
        "--scope",
        choices=["user", "project"],
        default="user",
        help="Install for the current user or one project.",
    )
    parser.add_argument(
        "--project-root",
        default=None,
        help="Project root for project scope (default: current directory).",
    )
    parser.add_argument("--dry-run", action="store_true", help="Plan without writing.")
    parser.add_argument("--yes", action="store_true", help="Skip the confirmation prompt.")
    parser.add_argument("--uninstall", action="store_true", help="Remove installed files.")
    parser.add_argument("--json", action="store_true", help="Machine-readable output.")
    return parser


def _print_results(
    results: list[Result], *, dry_run: bool, scope: str, harnesses: list[str], as_json: bool
) -> None:
    if as_json:
        print(
            json.dumps(
                {
                    "ok": True,
                    "dry_run": dry_run,
                    "scope": scope,
                    "harnesses": harnesses,
                    "results": [
                        {
                            "harness": result.action.harness,
                            "kind": result.action.kind,
                            "path": str(result.action.path) if result.action.path else None,
                            "status": result.status,
                            "detail": result.detail,
                        }
                        for result in results
                    ],
                },
                indent=2,
            )
        )
        return
    for result in results:
        location = str(result.action.path) if result.action.path else result.detail
        print(f"{result.status:9} {result.action.harness:12} {location}")
        if result.action.kind == "manual":
            print(f"  run: {result.detail}")


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    home = Path.home()
    root = (
        Path(args.project_root).expanduser().resolve()
        if args.project_root
        else Path.cwd()
    )

    try:
        harnesses = resolve_harnesses(args.harness or ["auto"], home, args.scope)
        if args.uninstall:
            results = uninstall(args.scope, home, root, dry_run=args.dry_run)
        else:
            plan = build_plan(harnesses, args.scope, home, root)
            if not args.dry_run and not args.yes:
                if not sys.stdin.isatty():
                    raise InstallerError(
                        "confirmation",
                        "refusing to write without --yes when stdin is not a TTY",
                    )
                try:
                    answer = input("Install ArchGuard? [y/N] ").strip().lower()
                except EOFError as exc:
                    raise InstallerError(
                        "confirmation",
                        "no input available; pass --yes to install non-interactively",
                    ) from exc
                if answer not in ("y", "yes"):
                    print("aborted", file=sys.stderr)
                    return 1
            results = apply_plan(
                plan, args.scope, home, root, dry_run=args.dry_run
            )
    except (InstallerError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    _print_results(
        results,
        dry_run=args.dry_run,
        scope=args.scope,
        harnesses=harnesses,
        as_json=args.json,
    )
    if not args.uninstall and not args.dry_run:
        _warn_when_server_unreachable(results)
    return 0


def _warn_when_server_unreachable(results: list[Result]) -> None:
    """Warn when the MCP config points at a server binary not on PATH.

    The harness spawns ``archguard-mcp`` itself; if the entry point is not
    installed or its directory is not on PATH, every tool call fails. This
    check catches that before the user restarts the client.
    """
    import shutil

    registers_server = any(
        result.action.kind in ("config-key", "manual") for result in results
    )
    if not registers_server:
        return
    if shutil.which("archguard-mcp") is None:
        print(
            "warning: archguard-mcp was not found on PATH. The harness will "
            "not be able to start the server until the ArchGuard scripts "
            "directory is on PATH (or reinstall so the entry point lands "
            "somewhere it is). Fallback: run the CLI directly with "
            "`python -m archguard`.",
            file=sys.stderr,
        )
