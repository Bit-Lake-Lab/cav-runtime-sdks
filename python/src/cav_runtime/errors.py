"""Errors the runtime reports."""

from __future__ import annotations

import json
from typing import Any


class CavRuntimeError(Exception):
    """A call the runtime refused or that failed.

    ``code`` is the runtime's error code (``MESH-E-...``), for instance
    ``MESH-E-NO-SPACE``, ``MESH-E-SOURCE-UNREACHABLE`` or ``MESH-E-CANCELLED``.
    """

    def __init__(self, message: str, code: str = "MESH-E-UNKNOWN", type: str | None = None):
        super().__init__(message)
        self.message = message
        self.code = code
        self.type = type or code

    def __str__(self) -> str:
        return f"{self.code}: {self.message}"


class CancelledError(CavRuntimeError):
    """The call stopped because a callback asked it to (``MESH-E-CANCELLED``)."""


def from_json(text: str | None) -> CavRuntimeError:
    """The exception for an error the runtime returned as JSON."""
    if not text:
        return CavRuntimeError("the runtime failed without saying why")
    try:
        body: Any = json.loads(text)
        err = body.get("error", body) if isinstance(body, dict) else {}
        message = str(err.get("message") or text)
        code = str(err.get("code") or err.get("type") or "MESH-E-UNKNOWN")
        kind = err.get("type")
    except (ValueError, AttributeError):
        message, code, kind = text, "MESH-E-UNKNOWN", None
    cls = CancelledError if code == "MESH-E-CANCELLED" else CavRuntimeError
    return cls(message, code, kind)
