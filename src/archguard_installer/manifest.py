"""Install manifest: what ArchGuard owns, so uninstall can be precise."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

MANIFEST_VERSION = 1
MANIFEST_DIR = ".archguard"
MANIFEST_NAME = "install-manifest.json"


def checksum(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def file_checksum(path: Path) -> str | None:
    try:
        return checksum(path.read_bytes())
    except OSError:
        return None


@dataclass
class ManifestEntry:
    path: str
    kind: str
    sha256: str
    version: str
    key_path: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "path": self.path,
            "kind": self.kind,
            "sha256": self.sha256,
            "version": self.version,
        }
        if self.key_path:
            payload["key_path"] = list(self.key_path)
        return payload

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ManifestEntry":
        return cls(
            path=str(data["path"]),
            kind=str(data["kind"]),
            sha256=str(data["sha256"]),
            version=str(data.get("version", "")),
            key_path=list(data.get("key_path", [])),
        )


@dataclass
class Manifest:
    path: Path
    engine_version: str
    entries: list[ManifestEntry] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "manifest_version": MANIFEST_VERSION,
            "engine_version": self.engine_version,
            "entries": [entry.to_dict() for entry in self.entries],
        }

    def upsert(self, entry: ManifestEntry) -> None:
        for index, existing in enumerate(self.entries):
            if existing.path == entry.path and existing.kind == entry.kind:
                self.entries[index] = entry
                return
        self.entries.append(entry)

    def remove(self, path: str, kind: str) -> None:
        self.entries = [
            entry
            for entry in self.entries
            if not (entry.path == path and entry.kind == kind)
        ]

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps(self.to_dict(), indent=2) + "\n", encoding="utf-8"
        )

    def delete_if_empty(self) -> None:
        if not self.entries and self.path.exists():
            self.path.unlink()


def manifest_path(scope: str, home: Path, project_root: Path) -> Path:
    if scope == "user":
        return home / MANIFEST_DIR / MANIFEST_NAME
    return project_root / MANIFEST_DIR / MANIFEST_NAME


def load_manifest(path: Path, engine_version: str) -> Manifest:
    if not path.is_file():
        return Manifest(path=path, engine_version=engine_version)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        entries = [ManifestEntry.from_dict(item) for item in data.get("entries", [])]
    except (OSError, ValueError, KeyError) as exc:
        raise ValueError(f"invalid install manifest {path}: {exc}") from exc
    return Manifest(path=path, engine_version=engine_version, entries=entries)
