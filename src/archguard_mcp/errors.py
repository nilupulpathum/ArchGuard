"""Structured error taxonomy for the MCP adapter.

Every tool failure is returned as a stable, machine-readable payload. Nothing
here decides a verdict; errors mean the tool could not run, not that the
repository failed a rule.
"""

from __future__ import annotations

from typing import Any

from archguard.application.reporting import SCHEMA_VERSION, engine_block

ERROR_CODES = frozenset(
    {
        "root_not_allowed",
        "not_a_directory",
        "too_large",
        "config_invalid",
        "rule_definition_invalid",
        "invalid_argument",
        "internal",
    }
)


class ToolFailure(Exception):
    """A tool-level failure with a stable code and optional details."""

    def __init__(
        self,
        code: str,
        message: str,
        details: dict[str, Any] | None = None,
    ) -> None:
        if code not in ERROR_CODES:
            raise ValueError(f"unknown tool error code: {code!r}")
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details or {}

    def to_payload(self) -> dict[str, Any]:
        return error_payload(self.code, self.message, self.details)


def error_payload(
    code: str, message: str, details: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Build the documented error payload."""
    if code not in ERROR_CODES:
        raise ValueError(f"unknown tool error code: {code!r}")
    return {
        "ok": False,
        "schema_version": SCHEMA_VERSION,
        "engine": engine_block(),
        "error": {
            "code": code,
            "message": message,
            "details": details or {},
        },
    }
