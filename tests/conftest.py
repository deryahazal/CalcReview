from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
EXTERNAL = ROOT / "data" / "external"
GOLDEN = ROOT / "tests" / "golden"
SCHEMAS = ROOT / "schemas"
STUDY_SCHEMA_PATH = ROOT / "src" / "calcreview" / "schemas" / "study.schema.json"


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


MANIFEST_HASHES = {
    e["name"]: e["sha256"]
    for e in (lambda m: m["files"] + m["synthetic"])(load_json(EXTERNAL / "manifest.json"))
}


def golden_cases() -> list[Path]:
    return sorted((GOLDEN / "cases").glob("*.json"))


def golden_files() -> list[Path]:
    return sorted((GOLDEN / "files").glob("*.json"))


def golden_fingerprints() -> dict[str, dict]:
    """Hand-read fingerprints keyed by file name (tests/golden/files)."""
    return {spec["file"]: spec["fields"] for spec in map(load_json, golden_files())}


def assert_matches_expected(result: dict, case: dict) -> None:
    """Compare an audit/evaluate result with a golden case's expectations."""
    import math

    tol = case.get("tolerance_kj_mol", 0.001)
    expected = case["expected"]
    assert result.get("reference_error") == expected.get("reference_error")
    for rec_id, exp in expected["records"].items():
        got = result["records"][rec_id]
        assert got["decision"] == exp["decision"], f"{rec_id}: {got['decision']} != {exp['decision']}"
        if "reason_fields" in exp:
            assert set(got["reason_fields"]) == set(exp["reason_fields"]), \
                f"{rec_id}: reasons {sorted(got['reason_fields'])} != {sorted(exp['reason_fields'])}"
        for key in ("relative_energy_kj_mol", "boltzmann_weight"):
            if key in exp:
                if exp[key] is None:
                    assert got.get(key) is None, f"{rec_id}.{key} must stay empty"
                else:
                    assert got.get(key) is not None and math.isclose(got[key], exp[key], abs_tol=tol), \
                        f"{rec_id}.{key}: {got.get(key)} != {exp[key]}"
        shown = {(e["file"], e["line"]) for e in got.get("evidence", [])}
        for ev in exp.get("evidence", []):
            assert (ev["file"], ev["line"]) in shown, f"{rec_id}: evidence {ev} not shown"


@pytest.fixture(scope="session")
def external_dir() -> Path:
    manifest = load_json(EXTERNAL / "manifest.json")
    names = [f["name"] for f in manifest["files"]] + [s["name"] for s in manifest["synthetic"]]
    missing = [n for n in names if not (EXTERNAL / n).exists()]
    if missing:
        pytest.skip(f"reference files missing ({len(missing)}); run: python scripts/fetch_samples.py")
    return EXTERNAL
