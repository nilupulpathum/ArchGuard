"""Installer error types."""

from __future__ import annotations


class InstallerError(Exception):
    """A refusal or failure that should stop the install."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
