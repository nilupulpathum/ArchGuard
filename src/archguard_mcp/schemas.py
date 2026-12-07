"""Tool names, descriptions, and JSON schemas for the MCP adapter.

Models choose tools from descriptions, so the descriptions carry the trigger
vocabulary. Schemas are plain JSON Schema objects: the server can derive its
own from type hints, but tests and documentation use these canonical shapes.
"""

from __future__ import annotations

from typing import Any

CHECK_DESCRIPTION = (
    "Run deterministic architecture checks on a repository. Returns layering "
    "violations, circular module dependencies, per-language coverage, and a "
    "policy gate with file/line evidence. Use before claiming a codebase's "
    "architecture is clean or after changing imports."
)

ANALYZE_DESCRIPTION = (
    "Inventory a repository for architecture analysis: files, languages, "
    "configured layer topology, policy summary, and extractor capabilities. "
    "Use to confirm what ArchGuard can analyze before a dependency or layering "
    "check."
)

RULES_DESCRIPTION = (
    "List the architecture rules in the active policy for a repository, "
    "including category, severity, evaluation mode, and enabled state. Use to "
    "explain which architecture or dependency policies apply."
)

EXPLAIN_DESCRIPTION = (
    "Explain one ArchGuard finding using the import edges and layer topology "
    "that produced it. Does not read file contents."
)

TOOL_DESCRIPTIONS: dict[str, str] = {
    "analyze_repository": ANALYZE_DESCRIPTION,
    "list_rules": RULES_DESCRIPTION,
    "check_repository": CHECK_DESCRIPTION,
    "explain_finding": EXPLAIN_DESCRIPTION,
}

_FAIL_ON = ["info", "warning", "error", "critical"]

TOOL_INPUT_SCHEMAS: dict[str, dict[str, Any]] = {
    "analyze_repository": {
        "type": "object",
        "properties": {
            "root": {
                "type": "string",
                "description": "Absolute or workspace-relative repository path.",
            }
        },
        "required": ["root"],
        "additionalProperties": False,
    },
    "list_rules": {
        "type": "object",
        "properties": {
            "root": {
                "type": "string",
                "description": "Absolute or workspace-relative repository path.",
            }
        },
        "required": ["root"],
        "additionalProperties": False,
    },
    "check_repository": {
        "type": "object",
        "properties": {
            "root": {
                "type": "string",
                "description": "Absolute or workspace-relative repository path.",
            },
            "fail_on": {
                "type": "string",
                "enum": _FAIL_ON,
                "default": "error",
                "description": "Fail the gate at this severity or above.",
            },
            "max_findings": {
                "type": "integer",
                "minimum": 1,
                "default": 500,
                "description": (
                    "Maximum findings to return. Hard-capped by the operator's "
                    "ARCHGUARD_MAX_FINDINGS setting."
                ),
            },
        },
        "required": ["root"],
        "additionalProperties": False,
    },
    "explain_finding": {
        "type": "object",
        "properties": {
            "root": {
                "type": "string",
                "description": "Absolute or workspace-relative repository path.",
            },
            "rule_id": {
                "type": "string",
                "description": "Rule id of the finding, for example ARCH-001.",
            },
            "path": {
                "type": "string",
                "description": "Repository-relative path of the finding location.",
            },
            "line": {
                "type": "integer",
                "minimum": 1,
                "description": "Optional line number to disambiguate findings.",
            },
        },
        "required": ["root", "rule_id", "path"],
        "additionalProperties": False,
    },
}

_ERROR_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["ok", "schema_version", "engine", "error"],
    "properties": {
        "ok": {"const": False},
        "schema_version": {"type": "integer"},
        "engine": {"type": "object"},
        "error": {
            "type": "object",
            "required": ["code", "message"],
            "properties": {
                "code": {"type": "string"},
                "message": {"type": "string"},
                "details": {"type": "object"},
            },
        },
    },
}

_ENGINE = {
    "type": "object",
    "required": ["name", "version"],
    "properties": {"name": {"type": "string"}, "version": {"type": "string"}},
}

TOOL_OUTPUT_SCHEMAS: dict[str, dict[str, Any]] = {
    "analyze_repository": {
        "type": "object",
        "required": ["ok", "schema_version", "engine", "project", "repository", "policy"],
        "properties": {
            "ok": {"const": True},
            "schema_version": {"type": "integer"},
            "engine": _ENGINE,
            "project": {"type": "string"},
            "repository": {"type": "object"},
            "policy": {"type": "object"},
            "policy_source": {"type": "string"},
        },
    },
    "list_rules": {
        "type": "object",
        "required": ["ok", "schema_version", "engine", "source", "policy", "rules"],
        "properties": {
            "ok": {"const": True},
            "schema_version": {"type": "integer"},
            "engine": _ENGINE,
            "source": {"type": "string"},
            "policy": {"type": "object"},
            "rules": {"type": "array", "items": {"type": "object"}},
        },
    },
    "check_repository": {
        "type": "object",
        "required": [
            "ok",
            "schema_version",
            "engine",
            "project",
            "config",
            "policy",
            "coverage",
            "gate",
            "exit_code",
            "findings",
            "outcomes",
            "truncated",
        ],
        "properties": {
            "ok": {"const": True},
            "schema_version": {"type": "integer"},
            "engine": _ENGINE,
            "project": {"type": "string"},
            "config": {"type": "object"},
            "policy": {"type": "object"},
            "coverage": {"type": "object"},
            "gate": {"type": "object"},
            "exit_code": {"type": "integer", "enum": [0, 1, 3]},
            "findings": {"type": "array", "items": {"type": "object"}},
            "outcomes": {"type": "array", "items": {"type": "object"}},
            "truncated": {"type": "boolean"},
        },
    },
    "explain_finding": {
        "type": "object",
        "required": [
            "ok",
            "schema_version",
            "engine",
            "rule_id",
            "found",
            "match_count",
            "matches",
            "available",
            "coverage",
        ],
        "properties": {
            "ok": {"const": True},
            "schema_version": {"type": "integer"},
            "engine": _ENGINE,
            "rule_id": {"type": "string"},
            "found": {"type": "boolean"},
            "match_count": {"type": "integer"},
            "matches": {"type": "array", "items": {"type": "object"}},
            "available": {"type": "array", "items": {"type": "object"}},
            "coverage": {"type": "object"},
        },
    },
}

ERROR_SCHEMA = _ERROR_SCHEMA
