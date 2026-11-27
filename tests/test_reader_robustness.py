"""Reader checks beyond the hand-read golden fields:
- files the reader was not written against (optimisation, D3 dispersion),
- Windows line endings,
- an independent second source (cclib) for the numbers."""

from __future__ import annotations

import pytest

from calcreview import read_orca
from calcreview.crosscheck import cclib_discrepancies

# Hand-read from the files (line numbers checked with grep), not from the reader.
SPOT_CHECKS = [
    ("dvb_gopt.out", "job.type", "Opt", "input_echo", 179),
    ("dvb_gopt.out", "geometry.optimization", "converged", "output_line", 4392),
    ("dvb_gopt.out", "energy.E_final", -382.055133399486, "output_line", 7157),  # last of four
    ("dvb_gopt.out", "termination.normal", True, "output_line", 7347),
    ("dvb_gopt.out", "approx.ri", "RIJCOSX", "output_line", 757),
    ("dvb_gopt.out", "method.functional", "B3LYP", "input_echo", 179),
    ("dvb_gopt.out", "thermo.hessian_method", None, "not_found", None),
    ("dvb_dispersion_bp86_d3zero.out", "method.functional", "BP86", "input_echo", 186),
    ("dvb_dispersion_bp86_d3zero.out", "dispersion", "D3ZERO", "output_line", 2752),
    ("dvb_dispersion_bp86_d3zero.out", "approx.ri", "none", "input_echo", 186),
    ("dvb_dispersion_bp86_d3zero.out", "scf.convergence_level", "VeryTightSCF", "input_echo", 186),
    ("dvb_dispersion_bp86_d3zero.out", "energy.E_final", -382.331679393002, "output_line", 2781),
    ("dvb_dispersion_bp86_d3zero.out", "method.hamiltonian", "DFT", "output_line", 486),
]

REAL_FILES = ["water_hf_solvent_cpcm.log", "water_hf_solvent_cpcm_cosmo.log", "water_hf_solvent_smd.log",
              "dvb_ir.out", "dvb_raman.out", "dvb_gopt.out", "dvb_dispersion_bp86_d3zero.out"]


@pytest.mark.parametrize("name,field,value,origin,line", SPOT_CHECKS, ids=[f"{n}:{f}" for n, f, *_ in SPOT_CHECKS])
def test_unseen_file_spot_checks(external_dir, name, field, value, origin, line):
    fv = read_orca(external_dir / name)[field]
    assert fv["origin"] == origin
    assert fv["value"] == value
    if line is not None:
        assert fv["line"] == line


def test_crlf_line_endings_change_nothing(external_dir):
    lf = read_orca(external_dir / "water_hf_solvent_cpcm.log")
    crlf = read_orca(external_dir / "SYN_cpcm_crlf.log")
    assert crlf == lf


def test_banner_keywords_are_never_evidence(external_dir):
    """Contributor credits mention COSX, SMD and 'SCF Hessian' around lines 60-125."""
    for name in REAL_FILES:
        for field, fv in read_orca(external_dir / name).items():
            if fv.get("origin") == "output_line" and field != "program.version":
                assert fv["line"] > 130, f"{name}:{field} taken from the banner (line {fv['line']})"


@pytest.mark.parametrize("name", REAL_FILES)
def test_cclib_agrees_with_reader(external_dir, name):
    path = external_dir / name
    assert cclib_discrepancies(path, read_orca(path)) == []


def test_cclib_unit_factor_trap_is_real(external_dir):
    """Regression guard for the CODATA 2010 vs 2018 eV factor documented in crosscheck.py."""
    import cclib

    path = external_dir / "dvb_ir.out"
    ev = float(cclib.io.ccread(str(path)).scfenergies[-1])
    reader = read_orca(path)["energy.E_final"]["value"]
    assert abs(ev / 27.211386245988 - reader) > 1e-5      # naive CODATA 2018 back-conversion is off
    assert abs(ev / 27.21138505 - reader) < 1e-9          # cclib's own factor round-trips
