"""Marker-block editing for AGENTS.md and similar instruction files."""

from __future__ import annotations

from pathlib import Path

from .errors import InstallerError
from .patch_json import PatchResult

START = "<!-- archguard:start -->"
END = "<!-- archguard:end -->"


def wrap_block(content: str) -> str:
    body = content.strip("\n")
    return f"{START}\n{body}\n{END}"


def _split(text: str) -> tuple[str, str]:
    if START not in text and END not in text:
        return text, ""
    if START not in text or END not in text:
        raise InstallerError(
            "markers",
            "found only one ArchGuard marker; fix the file before installing",
        )
    before, rest = text.split(START, 1)
    inside, after = rest.split(END, 1)
    return before + after, inside


def upsert_block(path: Path, content: str, *, dry_run: bool = False) -> PatchResult:
    """Replace the marker block, or append it once when absent."""
    block = wrap_block(content)
    created = not path.exists()
    text = "" if created else path.read_text(encoding="utf-8")

    if START in text:
        _split(text)  # validates marker pairing
        before = text.split(START, 1)[0]
        after = text.split(END, 1)[1]
        updated = before + block + after
    elif text.strip():
        updated = text.rstrip("\n") + "\n\n" + block + "\n"
    else:
        updated = block + "\n"

    if updated == text:
        return PatchResult(path=path, changed=False, created=False)
    if dry_run:
        return PatchResult(path=path, changed=True, created=created)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(updated, encoding="utf-8")
    return PatchResult(path=path, changed=True, created=created)


def remove_block(path: Path, *, dry_run: bool = False) -> PatchResult:
    """Remove the marker block and keep everything outside it."""
    if not path.exists():
        return PatchResult(path=path, changed=False)
    text = path.read_text(encoding="utf-8")
    if START not in text and END not in text:
        return PatchResult(path=path, changed=False)
    _split(text)  # validates marker pairing

    before = text.split(START, 1)[0]
    after = text.split(END, 1)[1]
    updated = (before.rstrip("\n") + "\n" + after.lstrip("\n")).strip("\n")
    if updated:
        updated += "\n"

    if dry_run:
        return PatchResult(path=path, changed=True)
    if not updated:
        path.unlink()
    else:
        path.write_text(updated, encoding="utf-8")
    return PatchResult(path=path, changed=True)
