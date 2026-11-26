"""Numerical contract from the plan (section 6). Red until week 5."""

from __future__ import annotations

import math

from calcreview import KJ_PER_MOL_PER_HARTREE, relative_energies


def test_conversion_constant():
    # CODATA 2018: E_h * N_A = 2625.4996394799 kJ/mol
    assert math.isclose(KJ_PER_MOL_PER_HARTREE, 2625.4996394799, rel_tol=1e-9)


def test_plan_acceptance_example():
    # G_a = -100.000000 Eh, G_b = -99.999000 Eh, reference a -> 0.00 and +2.63 kJ/mol
    out = relative_energies({"a": -100.000000, "b": -99.999000}, reference="a")
    assert out["a"] == 0.0
    assert round(out["b"], 2) == 2.63


def test_missing_value_stays_empty():
    out = relative_energies({"a": -100.0, "b": None}, reference="a")
    assert out["b"] is None


def test_no_rounding_before_difference():
    # Differences are taken on full-precision values; the CPCM/SMD water pair differs by 0.0157 kJ/mol.
    out = relative_energies({"cpcm": -74.967672596588, "smd": -74.967666633980}, reference="cpcm")
    assert math.isclose(out["smd"], 0.015654825, abs_tol=1e-6)
