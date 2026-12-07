"""Extractor capability metadata.

This is a deliberately small seam for the language-agnostic track (S8/L0).
``tier`` is the coverage tier reported in the JSON contract: tier 1 means full
import extraction. Languages with files but no capability entry are reported
as ``not_analyzed`` rather than silently treated as clean.
"""

from __future__ import annotations

from typing import Any

EXTRACTOR_CAPABILITIES: dict[str, dict[str, Any]] = {
    "python": {"tier": 1, "available": True},
    # Tier 2: conservative regex extraction. Relative specifiers resolve;
    # bare and external specifiers are counted as unresolved.
    "typescript": {"tier": 2, "available": True},
    "javascript": {"tier": 2, "available": True},
}
