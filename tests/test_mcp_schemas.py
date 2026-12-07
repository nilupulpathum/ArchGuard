"""Schema and description tests for the MCP adapter."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from archguard_mcp.schemas import (
    TOOL_DESCRIPTIONS,
    TOOL_INPUT_SCHEMAS,
    TOOL_OUTPUT_SCHEMAS,
)
from archguard_mcp.tools import call_tool

try:  # optional dev dependency
    import jsonschema
except ImportError:  # pragma: no cover
    jsonschema = None

TRIGGER_TERMS = ("architecture", "layering", "dependency", "circular", "import")


def _repo(root: Path) -> None:
    (root / "src" / "domain").mkdir(parents=True)
    (root / "src" / "ui").mkdir(parents=True)
    (root / "src" / "domain" / "order.py").write_text("from src.ui import views\n")
    (root / "src" / "ui" / "views.py").write_text("x = 1\n")
    (root / "archguard.toml").write_text(
        '[project]\nname = "v"\n\n[architecture.layers]\n'
        'ui = ["src/ui"]\ndomain = ["src/domain"]\n'
    )


class SchemaTests(unittest.TestCase):
    def test_every_tool_has_description_and_schemas(self):
        self.assertEqual(set(TOOL_DESCRIPTIONS), set(TOOL_INPUT_SCHEMAS))
        self.assertEqual(set(TOOL_DESCRIPTIONS), set(TOOL_OUTPUT_SCHEMAS))

    def test_descriptions_carry_trigger_vocabulary(self):
        for name, description in TOOL_DESCRIPTIONS.items():
            self.assertTrue(description.strip(), name)
        combined = " ".join(TOOL_DESCRIPTIONS.values()).lower()
        for term in TRIGGER_TERMS:
            self.assertIn(term, combined)

    def test_input_schemas_are_closed_objects(self):
        for name, schema in TOOL_INPUT_SCHEMAS.items():
            self.assertEqual(schema["type"], "object", name)
            self.assertFalse(schema["additionalProperties"], name)
            self.assertIn("root", schema["required"], name)

    @unittest.skipIf(jsonschema is None, "jsonschema is not installed")
    def test_successful_outputs_match_schemas(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(
            os.environ, {"ARCHGUARD_ALLOWED_ROOTS": tmp}
        ):
            root = Path(tmp)
            _repo(root)
            calls = {
                "analyze_repository": {"root": tmp},
                "list_rules": {"root": tmp},
                "check_repository": {"root": tmp},
                "explain_finding": {
                    "root": tmp,
                    "rule_id": "ARCH-001",
                    "path": "src/domain/order.py",
                },
            }
            for name, arguments in calls.items():
                payload = call_tool(name, arguments)
                jsonschema.validate(payload, TOOL_OUTPUT_SCHEMAS[name])

    @unittest.skipIf(jsonschema is None, "jsonschema is not installed")
    def test_error_payload_matches_schema(self):
        from archguard_mcp.schemas import ERROR_SCHEMA

        payload = call_tool("check_repository", {"root": "missing"})
        jsonschema.validate(payload, ERROR_SCHEMA)


if __name__ == "__main__":
    unittest.main()
