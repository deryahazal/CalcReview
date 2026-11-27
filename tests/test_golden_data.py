"""Checks on the test data itself. These must be green from week 1:
if they fail, the golden expectations (not the code) are wrong."""

from __future__ import annotations

import hashlib

import pytest
import yaml
from jsonschema import Draft202012Validator
from referencing import Registry, Resource

from conftest import EXTERNAL, ROOT, SCHEMAS, golden_cases, golden_files, load_json

STUDY_SCHEMA = load_json(SCHEMAS / "study.schema.json")
CASE_SCHEMA = load_json(SCHEMAS / "golden_case.schema.json")
REGISTRY = Registry().with_resource("study.schema.json", Resource.from_contents(STUDY_SCHEMA))
CASE_VALIDATOR = Draft202012Validator(CASE_SCHEMA, registry=REGISTRY)
STUDY_VALIDATOR = Draft202012Validator(STUDY_SCHEMA)
MANIFEST = load_json(EXTERNAL / "manifest.json")
KNOWN_FILES = {f["name"] for f in MANIFEST["files"]} | {s["name"] for s in MANIFEST["synthetic"]}


def test_schemas_are_valid():
    Draft202012Validator.check_schema(STUDY_SCHEMA)
    Draft202012Validator.check_schema(CASE_SCHEMA)


def test_example_study_is_valid():
    study = yaml.safe_load((ROOT / "examples" / "study.example.yml").read_text(encoding="utf-8"))
    assert list(STUDY_VALIDATOR.iter_errors(study)) == []


def test_series_study_is_valid():
    study = yaml.safe_load((ROOT / "data" / "series" / "ethanediol" / "study.yml").read_text(encoding="utf-8"))
    assert list(STUDY_VALIDATOR.iter_errors(study)) == []


def test_invalid_example_reports_each_problem():
    study = yaml.safe_load((ROOT / "examples" / "study.invalid.yml").read_text(encoding="utf-8"))
    paths = {"/".join(map(str, e.absolute_path)) for e in STUDY_VALIDATOR.iter_errors(study)}
    assert {"target", "records/0", "allowed_to_vary/0"} <= paths


@pytest.mark.parametrize("case_path", golden_cases(), ids=lambda p: p.stem)
def test_golden_case_is_well_formed(case_path):
    case = load_json(case_path)
    errors = [f"{'/'.join(map(str, e.absolute_path))}: {e.message}" for e in CASE_VALIDATOR.iter_errors(case)]
    assert errors == []
    assert case["id"] == case_path.stem
    ids = [r["id"] for r in case["study"]["records"]]
    assert set(case["expected"]["records"]) == set(ids), "every record needs an expected decision"
    assert {r["file"] for r in case["study"]["records"]} <= KNOWN_FILES
    ref = case["study"]["reference"]
    if case["study"]["purpose"] == "protocol_review":
        assert all(r["decision"] == "not_applicable" for r in case["expected"]["records"].values())
    elif ref != "lowest_eligible" and "reference_error" not in case["expected"]:
        assert case["expected"]["records"][ref]["decision"] == "eligible"
        assert case["expected"]["records"][ref]["relative_energy_kj_mol"] == 0.0
    for rec in case["expected"]["records"].values():
        if rec["decision"] != "eligible" and "relative_energy_kj_mol" in rec:
            assert rec["relative_energy_kj_mol"] is None, "excluded records must not get a relative energy"


@pytest.mark.parametrize("file_path", golden_files(), ids=lambda p: p.stem)
def test_golden_file_quotes_match_source_lines(file_path, external_dir):
    spec = load_json(file_path)
    lines = (external_dir / spec["file"]).read_text(encoding="utf-8").split("\n")
    for field, d in spec["fields"].items():
        if d["origin"] == "not_found":
            assert "searched" in d, f"{field}: a missing value must say where it was searched"
            continue
        assert d["quote"] in lines[d["line"] - 1], f"{field}: line {d['line']} does not contain the quote"


@pytest.mark.parametrize("case_path", golden_cases(), ids=lambda p: p.stem)
def test_case_evidence_lines_are_documented(case_path):
    """Every evidence line named in a case must be one of the hand-read lines of that file."""
    case = load_json(case_path)
    documented = {}
    for fp in golden_files():
        spec = load_json(fp)
        documented[spec["file"]] = {d.get("line") for d in spec["fields"].values()}
    for rec in case["expected"]["records"].values():
        for ev in rec.get("evidence", []):
            assert ev["line"] in documented[ev["file"]], f"{ev} is not in tests/golden/files"


def test_reference_file_hashes(external_dir):
    for entry in MANIFEST["files"] + MANIFEST["synthetic"]:
        digest = hashlib.sha256((external_dir / entry["name"]).read_bytes()).hexdigest()
        assert digest == entry["sha256"], entry["name"]
