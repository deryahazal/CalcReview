"""ORCA output reader (weeks 3-4).

``read_orca`` returns a protocol fingerprint: ``field -> FieldValue`` with the
same shape as tests/golden/files/*.json (value, origin, line, quote, unit, or
origin "not_found" with the searched range). tests/test_extraction.py checks it
field by field against the hand-read golden files.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any


def read_orca(path: Path) -> dict[str, dict[str, Any]]:
    raise NotImplementedError("read_orca: planned for weeks 3-4")
