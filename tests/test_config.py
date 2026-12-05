"""Tests for configuration management."""

import tempfile
import unittest
from pathlib import Path

from archguard.config import (
    ArchguardConfig,
    ConfigError,
    config_from_dict,
    find_config,
    load_config,
    load_effective_config,
)

VALID_TOML = """\
[project]
name = "demo"

[analysis]
exclude = ["docs", "sandbox/"]

[policy]
name = "default"
rules_dir = "archguard-rules"
"""


class LoadConfigTests(unittest.TestCase):
    def _write(self, directory: Path, content: str) -> Path:
        path = directory / "archguard.toml"
        path.write_text(content, encoding="utf-8")
        return path

    def test_valid_config_parsed(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write(Path(tmp), VALID_TOML)
            config = load_config(path)
        self.assertEqual(config.project_name, "demo")
        self.assertEqual(config.exclude_paths, ("docs", "sandbox/"))
        self.assertEqual(config.policy_name, "default")
        self.assertEqual(config.rules_dir, "archguard-rules")

    def test_layers_parsed_in_order(self):
        toml = """\
[project]
name = "demo"

[architecture.layers]
ui = ["src/ui"]
application = ["src/application"]
domain = ["src/domain"]
"""
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write(Path(tmp), toml)
            config = load_config(path)
        self.assertEqual(
            config.layers,
            (
                ("ui", ("src/ui",)),
                ("application", ("src/application",)),
                ("domain", ("src/domain",)),
            ),
        )
        self.assertEqual(config.layer_names(), ("ui", "application", "domain"))

    def test_layer_for_path_matches_first_prefix(self):
        toml = """\
[architecture.layers]
ui = ["src/ui"]
domain = ["src/domain", "src/app/core"]
"""
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write(Path(tmp), toml)
            config = load_config(path)
        self.assertEqual(config.layer_for_path("src/ui/views.py"), "ui")
        self.assertEqual(config.layer_for_path("src/app/core/x.py"), "domain")
        self.assertIsNone(config.layer_for_path("src/other/x.py"))

    def test_empty_layer_prefix_list_rejected(self):
        toml = """\
[architecture.layers]
ui = []
"""
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write(Path(tmp), toml)
            with self.assertRaises(ConfigError):
                load_config(path)

    def test_overlapping_layer_prefixes_rejected(self):
        toml = """\
[architecture.layers]
ui = ["src"]
domain = ["src/domain"]
"""
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write(Path(tmp), toml)
            with self.assertRaises(ConfigError):
                load_config(path)

    def test_duplicate_layer_name_rejected(self):
        toml = """\
[architecture.layers]
ui = ["src/ui"]
ui = ["src/api"]
"""
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write(Path(tmp), toml)
            with self.assertRaises(ConfigError):
                load_config(path)

    def test_no_layers_when_section_absent(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write(Path(tmp), VALID_TOML)
            config = load_config(path)
        self.assertEqual(config.layers, ())
        self.assertIsNone(config.layer_for_path("src/x.py"))


    def test_missing_file_raises_file_not_found(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(FileNotFoundError):
                load_config(Path(tmp) / "archguard.toml")

    def test_invalid_toml_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write(Path(tmp), "[project\nname = ")
            with self.assertRaises(ConfigError):
                load_config(path)

    def test_bad_exclude_type_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write(Path(tmp), "[analysis]\nexclude = \"docs\"\n")
            with self.assertRaises(ConfigError):
                load_config(path)

    def test_empty_project_name_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write(Path(tmp), "[project]\nname = \"  \"\n")
            with self.assertRaises(ConfigError):
                load_config(path)

    def test_minimal_config_gets_defaults(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write(Path(tmp), "")
            config = load_config(path)
        self.assertEqual(config, ArchguardConfig())


class ConfigFromDictLayerTests(unittest.TestCase):
    def test_layers_parsed_directly(self):
        config = config_from_dict(
            {"architecture": {"layers": {"ui": ["src/ui"], "domain": ["src/domain"]}}}
        )
        self.assertEqual(
            config.layers,
            (("ui", ("src/ui",)), ("domain", ("src/domain",))),
        )

    def test_layer_prefixes_must_be_list(self):
        with self.assertRaises(ConfigError):
            config_from_dict({"architecture": {"layers": {"ui": "src/ui"}}})

    def test_layer_empty_prefix_rejected(self):
        with self.assertRaises(ConfigError):
            config_from_dict({"architecture": {"layers": {"ui": [""]}}})

    def test_layer_empty_prefix_list_rejected(self):
        with self.assertRaises(ConfigError):
            config_from_dict({"architecture": {"layers": {"ui": []}}})

    def test_overlapping_prefixes_rejected_directly(self):
        with self.assertRaises(ConfigError):
            config_from_dict(
                {"architecture": {"layers": {"ui": ["src"], "domain": ["src/domain"]}}}
            )


class FindConfigTests(unittest.TestCase):
    def test_finds_config_in_parent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "archguard.toml").write_text("", encoding="utf-8")
            nested = root / "a" / "b"
            nested.mkdir(parents=True)
            self.assertEqual(find_config(nested), root / "archguard.toml")

    def test_returns_none_when_absent(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(find_config(tmp))

    def test_effective_config_defaults_without_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            config, path = load_effective_config(tmp)
            self.assertEqual(config, ArchguardConfig())
            self.assertIsNone(path)


if __name__ == "__main__":
    unittest.main()
