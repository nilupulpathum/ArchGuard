"""Domain types for extraction results.

Extraction warnings describe an analysis outcome, not an infrastructure
detail. Keeping them in the domain lets the application layer report a failed
file without importing a concrete extractor.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ExtractionWarning:
    """A problem encountered while extracting a single file."""

    path: str
    reason: str
