"""Runtime compatibility checks with no third-party imports."""

from __future__ import annotations

import sys


def python_requirement_message(version: tuple[int, ...] | None = None) -> str | None:
    """Return an error string when Python is older than 3.9, else None.

    The tool runs on 3.9 (including the python.org macOS build). Older
    interpreters are rejected up front so the failure is not a syntax error
    deep in an annotation.
    """
    info = sys.version_info if version is None else version
    if info >= (3, 9):
        return None
    found = ".".join(str(part) for part in info[:3])
    return (
        f"Python 3.9 or newer is required. This interpreter is Python {found}. "
        "Create the virtualenv with Python 3.9+ (python3.9 or a newer python3) "
        "and install requirements again."
    )
