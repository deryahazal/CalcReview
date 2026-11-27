"""The decision engine applied to hand-read fingerprints (tests/golden/files).

This separates "are the rules right?" from "does the reader extract the right
values?". If a case fails here, either docs/decision_rules.md or the golden
expectation is wrong; the ORCA reader is not involved.
"""

from __future__ import annotations

import pytest

from calcreview.rules import evaluate
from conftest import MANIFEST_HASHES, assert_matches_expected, golden_cases, golden_fingerprints, load_json

CASES = [load_json(p) for p in golden_cases()]
FINGERPRINTS = golden_fingerprints()


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["id"])
def test_engine_reproduces_golden_case(case):
    if case["status"] == "v1":
        pytest.skip("v1 case (needs GoodVibes input and evidence for eligible records)")
    records = case["study"]["records"]
    fps = {r["id"]: FINGERPRINTS[r["file"]] for r in records}
    hashes = {r["id"]: MANIFEST_HASHES[r["file"]] for r in records}
    assert_matches_expected(evaluate(fps, case["study"], hashes), case)
