"""Unit tests for docs/decision_rules.md, one block per section."""

from __future__ import annotations

import math

import pytest

from calcreview.energies import KJ_PER_MOL_PER_HARTREE, boltzmann_weights, relative_energies
from calcreview.rules import (
    ELECTRONIC_FIELDS, INSUFFICIENT, MISMATCH, OK, SOLVATION_FIELDS, THERMO_FIELDS,
    check_requirements, choose_reference, combine, compare_field, evaluate, fixed_fields,
)


def V(value, line=1):
    return {"value": value, "origin": "output_line", "line": line, "quote": str(value)}


def NF(value=None):
    return {"value": value, "origin": "not_found", "searched": "whole file"}


# §1 ---------------------------------------------------------------------------

def test_conformer_ranking_fixes_solvation_and_thermo_for_g():
    fixed = fixed_fields("conformer_ranking", "G")
    assert set(SOLVATION_FIELDS) <= set(fixed) and set(THERMO_FIELDS) <= set(fixed)
    assert "job.type" not in fixed


def test_thermo_fields_ignored_for_target_e():
    assert not set(THERMO_FIELDS) & set(fixed_fields("conformer_ranking", "E"))


def test_solvent_effect_frees_solvation_only():
    fixed = set(fixed_fields("solvent_effect", "E"))
    assert not fixed & set(SOLVATION_FIELDS)
    assert set(ELECTRONIC_FIELDS) <= fixed


def test_allowed_to_vary_removes_fields():
    assert "thermo.hessian_method" not in fixed_fields("conformer_ranking", "G", ["thermo.hessian_method"])


def test_protocol_review_fixes_nothing():
    assert fixed_fields("protocol_review", "G") == ()


def test_unknown_purpose_rejected():
    with pytest.raises(ValueError):
        fixed_fields("stability", "E")


# §2 ---------------------------------------------------------------------------

@pytest.mark.parametrize("ref,rec,expected", [
    (V("CPCM"), V("cpcm "), OK),
    (V("CPCM"), V("COSMO"), MISMATCH),
    (V(2.3741), V(2.3741000001), OK),
    (V(1.4970), V(1.4961), MISMATCH),
    (V("CPCM"), NF(), INSUFFICIENT),
    (NF(), V("CPCM"), INSUFFICIENT),
    (None, V("CPCM"), INSUFFICIENT),
    (NF("none"), NF("none"), OK),
    (NF("none"), NF("D3BJ"), INSUFFICIENT),
    (None, None, OK),
    (V(True), V(1), MISMATCH),
])
def test_compare_field(ref, rec, expected):
    assert compare_field(ref, rec) == expected


# §3 ---------------------------------------------------------------------------

def good_fp(**overrides):
    fp = {
        "termination.normal": V(True), "scf.converged": V(True),
        "geometry.optimization": V("converged"), "energy.E_final": V(-1.0),
        "energy.G": V(-0.9), "stationary_point.n_imaginary": V(0),
    }
    fp.update(overrides)
    return fp


def test_requirements_pass():
    assert check_requirements(good_fp(), "G") == {}


def test_explicit_failure_is_mismatch_missing_is_insufficient():
    assert check_requirements(good_fp(**{"scf.converged": V(False)}), "E") == {"scf.converged": MISMATCH}
    assert check_requirements(good_fp(**{"termination.normal": NF()}), "E") == {"termination.normal": INSUFFICIENT}


def test_unconverged_optimisation_is_mismatch_even_with_normal_termination():
    assert check_requirements(good_fp(**{"geometry.optimization": V("not_converged")}), "E") == \
        {"geometry.optimization": MISMATCH}


def test_missing_g_is_not_filled_from_e():
    fp = good_fp()
    del fp["energy.G"]
    assert check_requirements(fp, "G")["energy.G"] == INSUFFICIENT
    assert check_requirements(fp, "E") == {}


def test_imaginary_mode_excludes_unless_minimum_not_required():
    fp = good_fp(**{"stationary_point.n_imaginary": V(1)})
    assert check_requirements(fp, "G") == {"stationary_point.n_imaginary": MISMATCH}
    assert check_requirements(fp, "E") == {"stationary_point.n_imaginary": MISMATCH}
    assert check_requirements(fp, "G", minimum_required=False) == {}
    assert check_requirements(fp, "E", minimum_required=False) == {}


def single_point(**overrides):
    fp = good_fp(**{"geometry.optimization": {"value": "not_requested", "origin": "version_default"}})
    del fp["stationary_point.n_imaginary"], fp["energy.G"]
    fp.update(overrides)
    return fp


def test_single_point_has_no_minimum_evidence_for_e():
    # ethanediol D_sp: SP on the unoptimised start geometry would otherwise rank 4.75 kJ/mol too high
    assert check_requirements(single_point(), "E") == {"geometry.optimization": INSUFFICIENT}
    assert check_requirements(single_point(), "E", minimum_required=False) == {}


def test_e_minimum_evidence_from_optimisation_or_frequencies():
    assert check_requirements(single_point(**{"geometry.optimization": V("converged")}), "E") == {}
    # Freq job on an optimised geometry: no optimisation in the file, but zero imaginary modes
    assert check_requirements(single_point(**{"stationary_point.n_imaginary": V(0)}), "E") == {}


def test_unconverged_optimisation_stays_mismatch_with_minimum_check():
    fp = single_point(**{"geometry.optimization": V("not_converged")})
    assert check_requirements(fp, "E") == {"geometry.optimization": MISMATCH}


# §4 ---------------------------------------------------------------------------

def test_precedence():
    assert combine({}) == "eligible"
    assert combine({"a": INSUFFICIENT}) == INSUFFICIENT
    assert combine({"a": INSUFFICIENT, "b": MISMATCH}) == MISMATCH


def study(records, **kw):
    base = {"schema_version": "0.1", "series": "t", "purpose": "conformer_ranking", "target": "E",
            "reference": records[0], "records": [{"id": r, "file": f"{r}.out"} for r in records]}
    base.update(kw)
    return base


def test_duplicate_content_counted_once_and_listed_all_reasons():
    fps = {"a": good_fp(), "b": good_fp(), "c": good_fp(**{"scf.converged": V(False), "termination.normal": NF()})}
    res = evaluate(fps, study(["a", "b", "c"]), {"a": "h1", "b": "h1", "c": "h2"})
    assert res["records"]["b"]["decision"] == "not_applicable"
    assert res["records"]["b"]["reason_fields"] == ["record.duplicate"]
    assert res["records"]["b"]["boltzmann_weight"] is None
    assert res["records"]["c"]["decision"] == MISMATCH
    assert set(res["records"]["c"]["reason_fields"]) == {"scf.converged", "termination.normal"}
    assert res["records"]["a"]["boltzmann_weight"] == 1.0


# §5 ---------------------------------------------------------------------------

def test_named_reference_not_eligible_gives_no_relative_energies():
    fps = {"a": good_fp(**{"scf.converged": V(False)}), "b": good_fp()}
    res = evaluate(fps, study(["a", "b"]))
    assert res["reference_error"] == "reference_not_eligible"
    assert res["records"]["b"]["decision"] == "eligible"
    assert res["records"]["b"]["relative_energy_kj_mol"] is None


def test_lowest_eligible_and_tie():
    order = ["a", "b", "c"]
    decisions = {"a": "eligible", "b": "eligible", "c": "mismatch"}
    assert choose_reference("lowest_eligible", decisions, {"a": -1.0, "b": -1.5, "c": -9.0}, order) == ("b", None, False)
    assert choose_reference("lowest_eligible", decisions, {"a": -1.0, "b": -1.0 + 1e-9, "c": -9.0}, order) == ("a", None, True)
    assert choose_reference("lowest_eligible", {"a": "mismatch"}, {"a": -1.0}, ["a"]) == (None, "no_eligible_record", False)


# §6 ---------------------------------------------------------------------------

def test_relative_energies_worked_example():
    out = relative_energies({"a": -100.0, "b": -99.999, "c": None}, "a")
    assert out["a"] == 0.0 and round(out["b"], 2) == 2.63 and out["c"] is None


def test_relative_energies_missing_reference_value():
    assert relative_energies({"a": None, "b": -1.0}, "a") == {"a": None, "b": None}


def test_boltzmann_equal_energies_and_known_gap():
    assert boltzmann_weights({"a": -1.0, "b": -1.0}) == {"a": 0.5, "b": 0.5}
    gap_kj = 1.7319896
    w = boltzmann_weights({"low": -1.0, "high": -1.0 + gap_kj / KJ_PER_MOL_PER_HARTREE})
    rt = 8.314462618e-3 * 298.15
    assert math.isclose(w["low"], 1 / (1 + math.exp(-gap_kj / rt)), rel_tol=1e-9)
    assert math.isclose(sum(w.values()), 1.0)
