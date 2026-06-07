"""Ensure the repository root is importable so ``import src`` works.

``pyproject.toml`` also sets ``pythonpath = ["."]`` for pytest; this conftest
is a belt-and-braces fallback for running pytest from other entry points.
"""

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
