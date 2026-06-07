"""
Cross-platform I/O helpers.

Two small utilities used by the demo (``__main__``) blocks and the examples:

1. ``enable_utf8_stdout()`` - reconfigure stdout/stderr to UTF-8 so the Unicode
   characters used in the demos (checkmarks, Greek letters, arrows) don't crash
   on the legacy Windows console (cp1252).

2. ``output_path(filename)`` - return a portable, repo-relative path under
   ``<repo>/outputs/`` (created on demand) instead of a hard-coded Linux path.
"""

import os
import sys

# <repo>/outputs  (this file lives in <repo>/src/)
OUTPUT_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "outputs"
)


def enable_utf8_stdout() -> None:
    """Make stdout/stderr tolerate non-ASCII output on every platform.

    Safe to call multiple times and a no-op on streams that can't be
    reconfigured (e.g. when output is redirected through a custom wrapper).
    """
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (ValueError, OSError):
                pass


def output_path(filename: str) -> str:
    """Return an absolute path under the repo's ``outputs/`` directory.

    The directory is created if it does not already exist.
    """
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    return os.path.join(OUTPUT_DIR, filename)
