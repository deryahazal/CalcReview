"""ORCA reader acceptance tests: every hand-read field must be extracted with
the same value, origin and source line. Red until weeks 3-4."""

from __future__ import annotations

import math

import pytest

from calcreview import read_orca
from conftest import golden_files, load_json

pytestmark = pytest.mark.needs_reader

SPECS = [load_json(p) for p in golden_files()]
FIELD_CASES = [(spec["file"], field, fv) for spec in SPECS for field, fv in spec["fields"].items()]


@pytest.fixture(scope="module")
def parsed(external_dir):
    cache: dict[str, dict] = {}

    def get(name: str) -> dict:
        if name not in cache:
            cache[name] = read_orca(external_dir / name)
        return cache[name]

    return get


@pytest.mark.parametrize("name,field,expected", FIELD_CASES, ids=[f"{n}:{f}" for n, f, _ in FIELD_CASES])
def test_field_extracted(parsed, name, field, expected):
    got = parsed(name).get(field)
    assert got is not None, f"{field} missing from fingerprint"
    assert got["origin"] == expected["origin"]
    if isinstance(expected["value"], float):
        assert math.isclose(got["value"], expected["value"], rel_tol=1e-12, abs_tol=1e-12)
    else:
        assert got["value"] == expected["value"]
    if "line" in expected:
        assert got["line"] == expected["line"]
    if "unit" in expected:
        assert got["unit"] == expected["unit"]
