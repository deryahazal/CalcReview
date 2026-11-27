"""End-to-end acceptance tests: read real ORCA files, then decide.

Expected to FAIL (red) until the ORCA reader exists (weeks 3-4); the decision
engine itself is already checked on hand-read fingerprints in
tests/test_engine_on_golden.py. v1 cases are skipped.
"""

from __future__ import annotations

import pytest

import calcreview
from conftest import assert_matches_expected, golden_cases, load_json

CASES = [load_json(p) for p in golden_cases()]


@pytest.mark.needs_reader
@pytest.mark.parametrize("case", CASES, ids=lambda c: c["id"])
def test_golden_case_end_to_end(case, external_dir):
    if case["status"] == "v1":
        pytest.skip("v1 case")
    files = [external_dir / r["file"] for r in case["study"]["records"]]
    assert_matches_expected(calcreview.audit(files, case["study"]), case)
