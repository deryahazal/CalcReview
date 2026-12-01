"""The command line and the output folder (report.html, energies.csv, findings.json, run.json)."""

from __future__ import annotations

import csv
import json
import shutil
from pathlib import Path

import pytest
import yaml

import calcreview
from calcreview import Review, review
from calcreview.cli import main
from calcreview.report import OUTPUT_FILES, report_html
from calcreview.study import study_problems
from conftest import ROOT

EXAMPLE = ROOT / "examples" / "study.example.yml"
INVALID = ROOT / "examples" / "study.invalid.yml"
SERIES = ROOT / "data" / "series" / "ethanediol"


def _study_file(tmp_path: Path, **changes) -> Path:
    study = yaml.safe_load(EXAMPLE.read_text(encoding="utf-8"))
    study.update(changes)
    path = tmp_path / "study.yml"
    path.write_text(yaml.safe_dump(study, sort_keys=False), encoding="utf-8")
    return path


def test_version(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    assert calcreview.__version__ in capsys.readouterr().out


def test_audit_writes_all_outputs(external_dir, tmp_path, capsys):
    out = tmp_path / "review"
    code = main(["audit", str(external_dir), "--study", str(EXAMPLE), "--out", str(out)])
    assert code == 1  # the COSMO record is excluded
    assert sorted(p.name for p in out.iterdir()) == sorted(OUTPUT_FILES)
    printed = capsys.readouterr().out
    assert "cosmo" in printed and "solvation.epsilon_function" in printed

    rows = list(csv.DictReader((out / "energies.csv").open(encoding="utf-8")))
    by_id = {r["record"]: r for r in rows}
    assert by_id["cpcm"]["decision"] == "eligible" and by_id["cpcm"]["reference"] == "yes"
    assert float(by_id["cpcm"]["relative_kJ_mol"]) == 0.0
    assert by_id["cosmo"]["decision"] == "mismatch"
    assert by_id["cosmo"]["relative_kJ_mol"] == ""  # never ranked
    assert by_id["cosmo"]["energy_Eh"] != ""  # but its raw energy is still shown

    findings = json.loads((out / "findings.json").read_text(encoding="utf-8"))
    cosmo = findings["records"]["cosmo"]
    assert cosmo["reason_fields"] == ["solvation.epsilon_function"]
    detail = cosmo["findings"][0]
    assert detail["status"] == "mismatch"
    assert detail["record"]["value"] != detail["baseline"]["value"]
    assert detail["record"]["line"] > 0 and detail["record"]["quote"]

    run = json.loads((out / "run.json").read_text(encoding="utf-8"))
    assert run["calcreview_version"] == calcreview.__version__
    assert [i["record"] for i in run["inputs"]] == ["cpcm", "cosmo"]
    assert all(len(i["sha256"]) == 64 for i in run["inputs"])
    assert (out / "study.yml").read_bytes() == EXAMPLE.read_bytes()


def test_outputs_carry_no_absolute_paths(external_dir, tmp_path):
    out = tmp_path / "review"
    main(["audit", str(external_dir), "--study", str(EXAMPLE), "--out", str(out)])
    for name in OUTPUT_FILES:
        text = (out / name).read_text(encoding="utf-8")
        for path in (external_dir.resolve(), tmp_path.resolve(), ROOT.resolve()):
            assert str(path) not in text, f"{name} contains {path}"
            assert path.as_posix() not in text, f"{name} contains {path.as_posix()}"


def test_report_shows_evidence_lines(external_dir, tmp_path):
    out = tmp_path / "review"
    main(["audit", str(external_dir), "--study", str(EXAMPLE), "--out", str(out)])
    html = (out / "report.html").read_text(encoding="utf-8")
    findings = json.loads((out / "findings.json").read_text(encoding="utf-8"))
    detail = findings["records"]["cosmo"]["findings"][0]
    assert f"line {detail['record']['line']}" in html
    assert f"line {detail['baseline']['line']}" in html
    assert "Excluded records" in html and "cosmo: mismatch" in html
    assert "\u2013" not in html and "\u2014" not in html  # no en or em dashes
    assert "<script src" not in html and "<link" not in html  # single file, nothing external


def test_existing_report_is_not_replaced(external_dir, tmp_path, capsys):
    out = tmp_path / "review"
    args = ["audit", str(external_dir), "--study", str(EXAMPLE), "--out", str(out)]
    main(args)
    before = (out / "report.html").read_bytes()
    assert main(args) == 2
    assert "--overwrite" in capsys.readouterr().err
    assert (out / "report.html").read_bytes() == before
    assert main(args + ["--overwrite"]) == 1


def test_all_eligible_exits_zero(external_dir, tmp_path):
    study = _study_file(tmp_path, records=[{"id": "cpcm", "file": "water_hf_solvent_cpcm.log"}])
    assert main(["audit", str(external_dir), "--study", str(study), "--out", str(tmp_path / "r")]) == 0


def test_invalid_study_lists_every_problem(external_dir, tmp_path, capsys):
    code = main(["audit", str(external_dir), "--study", str(INVALID), "--out", str(tmp_path / "r")])
    assert code == 2
    err = capsys.readouterr().err
    assert "target" in err and "records[0]" in err and "allowed_to_vary[0]" in err
    assert not (tmp_path / "r").exists()


def test_reference_must_be_a_record():
    study = yaml.safe_load(EXAMPLE.read_text(encoding="utf-8"))
    study["reference"] = "nope"
    assert any("reference" in p for p in study_problems(study))
    study["reference"] = "lowest_eligible"
    study["records"].append(dict(study["records"][0]))
    assert any("more than once" in p for p in study_problems(study))


def test_missing_output_file(external_dir, tmp_path, capsys):
    study = _study_file(tmp_path, records=[{"id": "cpcm", "file": "no_such_file.out"}])
    assert main(["audit", str(external_dir), "--study", str(study), "--out", str(tmp_path / "r")]) == 2
    assert "no_such_file.out" in capsys.readouterr().err


def test_missing_study_and_outputs_folder(external_dir, tmp_path):
    assert main(["audit", str(external_dir), "--study", str(tmp_path / "none.yml")]) == 2
    assert main(["audit", str(tmp_path / "none"), "--study", str(EXAMPLE)]) == 2


def test_unreadable_file_does_not_stop_the_series(external_dir, tmp_path, monkeypatch):
    real = calcreview.read_orca

    def flaky(path):
        if Path(path).name == "water_hf_solvent_cpcm_cosmo.log":
            raise UnicodeError("cannot decode")
        return real(path)

    monkeypatch.setattr(calcreview, "read_orca", flaky)
    study = yaml.safe_load(EXAMPLE.read_text(encoding="utf-8"))
    files = [external_dir / r["file"] for r in study["records"]]
    rev = review(files, study)
    assert rev.result["records"]["cpcm"]["decision"] == "eligible"
    assert rev.result["records"]["cosmo"]["decision"] == "insufficient_evidence"
    assert "cannot decode" in rev.read_errors["cosmo"]
    assert "could not be read" in report_html(rev, "now")


def test_protocol_review(external_dir, tmp_path):
    study = _study_file(tmp_path, purpose="protocol_review")
    out = tmp_path / "r"
    assert main(["audit", str(external_dir), "--study", str(study), "--out", str(out)]) == 0
    html = (out / "report.html").read_text(encoding="utf-8")
    assert "<h2>Protocol fingerprints</h2>" in html and "<h2>Relative energies</h2>" not in html


def test_duplicate_file_is_named(external_dir, tmp_path):
    copy_dir = tmp_path / "outputs"
    copy_dir.mkdir()
    shutil.copy(external_dir / "water_hf_solvent_cpcm.log", copy_dir / "a.log")
    shutil.copy(external_dir / "water_hf_solvent_cpcm.log", copy_dir / "b.log")
    study = _study_file(tmp_path, reference="a", records=[{"id": "a", "file": "a.log"}, {"id": "b", "file": "b.log"}])
    out = tmp_path / "r"
    assert main(["audit", str(copy_dir), "--study", str(study), "--out", str(out)]) == 1
    findings = json.loads((out / "findings.json").read_text(encoding="utf-8"))
    assert findings["records"]["b"]["duplicate_of"] == "a"
    assert "identical to record <b>a</b>" in (out / "report.html").read_text(encoding="utf-8")


def test_report_escapes_text_from_outputs():
    hostile = "<script>alert(1)</script>"
    fp = {"termination.normal": {"value": True, "origin": "output_line", "line": 1, "quote": hostile},
          "scf.converged": {"value": True, "origin": "output_line", "line": 2, "quote": "ok"},
          "energy.E_final": {"value": -1.0, "origin": "output_line", "line": 3, "quote": "E"},
          "geometry.optimization": {"value": "converged", "origin": "output_line", "line": 4, "quote": "c"}}
    study = {"schema_version": "0.1", "series": hostile, "purpose": "conformer_ranking", "target": "E",
             "reference": "A", "records": [{"id": "A", "file": "a<b>.out", "conformer": hostile}]}
    result = calcreview.evaluate({"A": fp}, study, {"A": "0" * 64})
    rev = Review(study=study, result=result, fingerprints={"A": fp}, sha256={"A": "0" * 64}, sizes={"A": 1})
    html = report_html(rev, "now")
    assert hostile not in html
    assert "&lt;script&gt;" in html


def test_series_demo(tmp_path):
    outputs = next((SERIES / n for n in ("outputs", "runs") if (SERIES / n / "A.out").exists()), None)
    if outputs is None:
        pytest.skip("series outputs missing; see data/series/ethanediol/README.md")
    out = tmp_path / "review"
    assert main(["audit", str(outputs), "--study", str(SERIES / "study.yml"), "--out", str(out)]) == 1
    rows = {r["record"]: r for r in csv.DictReader((out / "energies.csv").open(encoding="utf-8"))}
    assert rows["A"]["decision"] == rows["B"]["decision"] == "eligible"
    assert rows["C"]["decision"] == "mismatch"
    assert rows["D"]["decision"] == "insufficient_evidence"
    weights = [float(rows[k]["boltzmann_weight"]) for k in ("A", "B")]
    assert abs(sum(weights) - 1.0) < 1e-12


def test_version_is_the_same_everywhere():
    import re

    citation = yaml.safe_load((ROOT / "CITATION.cff").read_text(encoding="utf-8"))
    project = re.search(r'^version = "([^"]+)"', (ROOT / "pyproject.toml").read_text(encoding="utf-8"), re.M)
    assert str(citation["version"]) == project.group(1) == calcreview.__version__
