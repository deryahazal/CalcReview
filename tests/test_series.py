"""The ethanediol series (data/series/ethanediol): real ORCA 6.1.1 runs.

The answer key is checked against the study schema always; the cases run only
when the outputs exist locally (outputs/ for committed copies, runs/ for a
fresh run). They are not redistributed until the ORCA licence question is
settled.
"""

from __future__ import annotations

import pytest
from jsonschema import Draft202012Validator

import calcreview
from conftest import ROOT, SCHEMAS, assert_matches_expected, load_json

SERIES = ROOT / "data" / "series" / "ethanediol"
KEY = load_json(SERIES / "answer_key.json")
STUDY_VALIDATOR = Draft202012Validator(load_json(SCHEMAS / "study.schema.json"))


def _outputs_dir():
    for name in ("outputs", "runs"):
        d = SERIES / name
        if (d / "A.out").exists():
            return d
    return None


@pytest.mark.parametrize("case", KEY["cases"], ids=lambda c: c["id"])
def test_answer_key_study_is_valid(case):
    assert list(STUDY_VALIDATOR.iter_errors(case["study"])) == []


@pytest.mark.parametrize("case", KEY["cases"], ids=lambda c: c["id"])
def test_series_case(case):
    outputs = _outputs_dir()
    if outputs is None:
        pytest.skip("series outputs missing; see data/series/ethanediol/README.md")
    files = [outputs / r["file"] for r in case["study"]["records"]]
    assert_matches_expected(calcreview.audit(files, case["study"]),
                            dict(case, tolerance_kj_mol=KEY["tolerance_kj_mol"]))
