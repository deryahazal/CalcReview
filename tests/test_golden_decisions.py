"""Acceptance tests: CalcReview's decisions against the hand-written golden cases.

These are expected to FAIL (red) until the audit pipeline exists (weeks 3-5).
v1 cases are skipped until the feature they need is in scope.
"""

from __future__ import annotations

import math

import pytest

import calcreview
from conftest import golden_cases, load_json

CASES = [load_json(p) for p in golden_cases()]


@pytest.mark.golden
@pytest.mark.parametrize("case", CASES, ids=lambda c: c["id"])
def test_golden_case(case, external_dir):
    if case["status"] == "v1":
        pytest.skip("v1 case")
    files = [external_dir / r["file"] for r in case["study"]["records"]]
    result = calcreview.audit(files, case["study"])
    tol = case.get("tolerance_kj_mol", 0.001)

    if "reference_error" in case["expected"]:
        assert result.get("reference_error") == case["expected"]["reference_error"]

    for rec_id, exp in case["expected"]["records"].items():
        got = result["records"][rec_id]
        assert got["decision"] == exp["decision"], rec_id
        if "reason_fields" in exp:
            assert set(got["reason_fields"]) == set(exp["reason_fields"]), rec_id
        for key in ("relative_energy_kj_mol", "boltzmann_weight"):
            if key in exp:
                if exp[key] is None:
                    assert got[key] is None, f"{rec_id}.{key} must stay empty"
                else:
                    assert got[key] is not None and math.isclose(got[key], exp[key], abs_tol=tol), f"{rec_id}.{key}"
        for ev in exp.get("evidence", []):
            shown = {(e["file"], e["line"]) for e in got.get("evidence", [])}
            assert (ev["file"], ev["line"]) in shown, f"{rec_id}: evidence {ev} not shown"
