"""Compatibility re-export: built-in rules moved to the domain layer.

Keep this module for one release so existing imports of
``archguard.infrastructure.builtin_rules`` keep working.
"""

from __future__ import annotations

from ..domain.builtin_rules import BUILTIN_RULES, builtin_policy

__all__ = ["BUILTIN_RULES", "builtin_policy"]
