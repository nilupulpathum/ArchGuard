"""MCP adapter for ArchGuard.

This package is an outer adapter: it composes the same application use cases
as the CLI and exposes them over the Model Context Protocol. It contains no
rule logic and never decides a verdict.

The official MCP SDK is an optional dependency. Importing this module does not
require it; only starting the server does.
"""

from __future__ import annotations

from .errors import ToolFailure, error_payload
from .tools import call_tool

__all__ = ["ToolFailure", "call_tool", "error_payload"]
