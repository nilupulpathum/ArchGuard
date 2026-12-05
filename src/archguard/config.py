"""Configuration management.

Configuration lives in ``archguard.toml`` (parsed with stdlib ``tomllib`` so
milestone 1 needs no third-party dependencies). The file is optional: when no
config is found, a default configuration is used.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

CONFIG_FILENAME = "archguard.toml"

DEFAULT_CONFIG_TEMPLATE = """\
# ArchGuard project configuration.
[project]
name = "my-service"

[analysis]
# Repo-relative paths to exclude from analysis.
exclude = []

[policy]
# Name of the policy to apply; "default" uses the built-in rules.
name = "default"
# Optional directory (relative to the repository root) with extra *.toml rules.
# rules_dir = "archguard-rules"

[architecture.layers]
# Layer topology: outermost -> innermost.
# A file matches the first layer whose prefix is a path prefix of the file.
# Example:
#   ui = ["src/ui"]
#   application = ["src/application"]
#   domain = ["src/domain"]
# Allows: ui -> application -> domain
# Forbids: domain -> ui, domain -> application, application -> ui
"""


class ConfigError(ValueError):
    """Raised when a configuration file exists but is invalid."""


@dataclass(frozen=True)
class ArchguardConfig:
    project_name: str = "unnamed"
    exclude_paths: tuple[str, ...] = ()
    policy_name: str = "default"
    rules_dir: str | None = None
    # Ordered layer topology: outermost -> innermost.
    # Each entry is (layer_name, (prefix, ...)). Empty when not configured.
    layers: tuple[tuple[str, tuple[str, ...]], ...] = ()

    def layer_names(self) -> tuple[str, ...]:
        return tuple(name for name, _ in self.layers)

    def layer_for_path(self, path: str) -> str | None:
        """Return the layer name whose prefix matches ``path``, or None.

        Matches the first configured layer (outermost first) whose prefix is a
        path prefix of ``path``. Returns None for unlayered files.
        """
        for name, prefixes in self.layers:
            for prefix in prefixes:
                cleaned = prefix.strip().strip("/")
                if not cleaned:
                    continue
                if path == cleaned or path.startswith(cleaned + "/"):
                    return name
        return None


def _is_path_prefix_overlap(a: str, b: str) -> bool:
    """Return True if path prefix ``a`` and ``b`` overlap (one contains the other)."""
    return a.startswith(b + "/") or b.startswith(a + "/") or a == b


def _validate_layers(raw: Any) -> tuple[tuple[str, tuple[str, ...]], ...]:
    """Validate and normalize the ``[architecture.layers]`` table."""
    if not isinstance(raw, Mapping):
        raise ConfigError("[architecture.layers] must be a table")
    if not raw:
        return ()
    seen_names: set[str] = set()
    seen_prefixes: list[str] = []
    result: list[tuple[str, tuple[str, ...]]] = []
    for name, prefixes in raw.items():
        if not isinstance(name, str) or not name.strip():
            raise ConfigError("layer names must be non-empty strings")
        if name in seen_names:
            raise ConfigError(f"duplicate layer name: {name!r}")
        seen_names.add(name)
        if not isinstance(prefixes, list) or not prefixes or not all(
            isinstance(p, str) and p.strip() for p in prefixes
        ):
            raise ConfigError(
                f"layer {name!r} must have a non-empty list of string prefixes"
            )
        cleaned = [p.strip().strip("/") for p in prefixes]
        for prefix in cleaned:
            for other in seen_prefixes:
                if _is_path_prefix_overlap(prefix, other):
                    raise ConfigError(
                        f"overlapping layer prefixes: {prefix!r} and {other!r}"
                    )
            seen_prefixes.append(prefix)
        result.append((name, tuple(cleaned)))
    return tuple(result)


def _section(data: Mapping[str, Any], name: str) -> Mapping[str, Any]:
    section = data.get(name, {})
    if not isinstance(section, Mapping):
        raise ConfigError(f"[{name}] section must be a table")
    return section


def config_from_dict(data: Mapping[str, Any]) -> ArchguardConfig:
    """Build config from parsed TOML data, validating types strictly."""
    if not isinstance(data, Mapping):
        raise ConfigError("configuration root must be a table")
    project = _section(data, "project")
    analysis = _section(data, "analysis")
    policy = _section(data, "policy")

    project_name = project.get("name", "unnamed")
    if not isinstance(project_name, str) or not project_name.strip():
        raise ConfigError("[project] name must be a non-empty string")

    exclude = analysis.get("exclude", [])
    if not isinstance(exclude, list) or not all(
        isinstance(item, str) for item in exclude
    ):
        raise ConfigError("[analysis] exclude must be a list of strings")

    policy_name = policy.get("name", "default")
    if not isinstance(policy_name, str) or not policy_name.strip():
        raise ConfigError("[policy] name must be a non-empty string")

    rules_dir = policy.get("rules_dir")
    if rules_dir is not None and not isinstance(rules_dir, str):
        raise ConfigError("[policy] rules_dir must be a string path")

    architecture = data.get("architecture", {})
    if not isinstance(architecture, Mapping):
        raise ConfigError("[architecture] must be a table")
    layers = _validate_layers(architecture.get("layers", {}))

    return ArchguardConfig(
        project_name=project_name,
        exclude_paths=tuple(exclude),
        policy_name=policy_name,
        rules_dir=rules_dir,
        layers=layers,
    )


def load_config(path: str | Path) -> ArchguardConfig:
    """Load configuration from an explicit file path."""
    config_path = Path(path)
    try:
        with config_path.open("rb") as handle:
            data = tomllib.load(handle)
    except FileNotFoundError:
        raise
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"invalid TOML in {config_path}: {exc}") from exc
    except OSError as exc:
        raise ConfigError(f"cannot read {config_path}: {exc}") from exc
    try:
        return config_from_dict(data)
    except ConfigError as exc:
        raise ConfigError(f"invalid configuration in {config_path}: {exc}") from exc


def find_config(start: str | Path) -> Path | None:
    """Search ``start`` and its parents for ``archguard.toml``."""
    current = Path(start).resolve()
    while True:
        candidate = current / CONFIG_FILENAME
        if candidate.is_file():
            return candidate
        parent = current.parent
        if parent == current:
            return None
        current = parent


def load_effective_config(
    repo_root: str | Path,
) -> tuple[ArchguardConfig, Path | None]:
    """Return ``(config, config_path)``; defaults when no file is found."""
    found = find_config(repo_root)
    if found is None:
        return ArchguardConfig(), None
    return load_config(found), found
