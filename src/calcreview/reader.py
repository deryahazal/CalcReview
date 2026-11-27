"""ORCA text-output reader: one protocol fingerprint per file.

``read_orca`` returns ``field -> FieldValue``, the same shape as
tests/golden/files/*.json:

    {"value": ..., "origin": "output_line" | "input_echo" | "version_default",
     "line": 1-based line number, "quote": the stripped source line, "unit": ...}
    {"value": inferred-or-None, "origin": "not_found", "searched": "...", "note": "..."}

Design rules (docs/fingerprint.md):
- Every value comes from one specific line, which is kept as evidence.
- Patterns are anchored to ORCA's own layout ("Name   Keyword  .... value"),
  never a bare keyword search, so the contributor banner ("COSX", "SMD",
  "SCF Hessian" in people's credits) can never count as a setting.
- The input echo shows what was *asked*; output lines show what was *done*.
  The input echo is used only when the output prints nothing for that field.
- A missing value is never guessed. It is ``not_found``; an inferred value
  ("none" when nothing was requested either) is labelled as such.

Tested field by field in tests/test_extraction.py. Verified on ORCA 6.0.1.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

FieldValue = dict[str, Any]

FUNCTIONALS = {
    name.casefold(): name for name in (
        "B3LYP", "B3LYP/G", "PBE0", "PBE", "BP86", "BLYP", "TPSS", "TPSSh", "TPSS0", "r2SCAN", "SCAN",
        "r2SCAN-3c", "B97-3c", "PBEh-3c", "HF-3c", "wB97X", "wB97X-D3", "wB97X-D4", "wB97X-V", "wB97M-V",
        "wB97X-D3BJ", "CAM-B3LYP", "M06", "M06-2X", "M06L", "B2PLYP", "DSD-BLYP", "revPBE", "revPBE0",
        "PW6B95", "B97M-V", "B97M-D3BJ", "r2SCAN0", "r2SCANh", "BHandHLYP", "LC-BLYP",
    )
}
JOB_TOKENS = {
    "sp": "SP", "energy": "SP",
    "opt": "Opt", "copt": "Opt", "zopt": "Opt", "gdiis-opt": "Opt", "looseopt": "Opt", "tightopt": "Opt",
    "verytightopt": "Opt", "normalopt": "Opt",
    "freq": "Freq", "anfreq": "Freq", "numfreq": "NumFreq",
}
SOLVATION_TOKEN = re.compile(r"^(cpcm|cpcmc|smd|cosmo|alpb|ddcosmo|cpcmx)(\(.*\))?$", re.IGNORECASE)
DISPERSION_TOKEN = re.compile(r"^(d2|d3|d3bj|d3zero|d4|d3(?:2)?|vv10|nl)$", re.IGNORECASE)
SCF_LEVELS = {"loosescf", "normalscf", "strongscf", "tightscf", "verytightscf", "extremescf", "sloppyscf"}

ECHO_LINE = re.compile(r"^\|\s*\d+>\s?(.*)$")


@dataclass
class _Echo:
    start: int  # 0-based index of the first echo line
    end: int    # 0-based index of the END OF INPUT line
    keyword_lines: list[tuple[int, list[str]]]  # (0-based index, tokens) of "! ..." lines
    block_text: str  # all echo lines lower-cased, for %block checks


class _Out:
    def __init__(self, path: Path):
        raw = path.read_bytes().decode("utf-8", errors="replace")
        # Split on \n only (not str.splitlines) so line numbers match editors and grep.
        self.lines = [ln[:-1] if ln.endswith("\r") else ln for ln in raw.split("\n")]
        self.n = len(self.lines)
        self.echo = self._read_echo()
        # Everything before "Your calculation utilizes ..." (or the echo) is the banner.
        self.body_start = next(
            (i for i, ln in enumerate(self.lines) if ln.startswith("Your calculation utilizes")),
            self.echo.start if self.echo else 0,
        )

    def _read_echo(self) -> _Echo | None:
        try:
            start = next(i for i, ln in enumerate(self.lines) if ln.strip() == "INPUT FILE")
            end = next(i for i in range(start, self.n) if "****END OF INPUT****" in self.lines[i])
        except StopIteration:
            return None
        kw, blocks = [], []
        for i in range(start, end):
            m = ECHO_LINE.match(self.lines[i])
            if not m:
                continue
            content = m.group(1).split("#", 1)[0]
            blocks.append(content.lower())
            if content.lstrip().startswith("!"):
                kw.append((i, content.lstrip()[1:].split()))
        return _Echo(start, end, kw, "\n".join(blocks))

    # search helpers -------------------------------------------------------------
    def first(self, pattern: str | re.Pattern, start: int | None = None, end: int | None = None):
        rx = re.compile(pattern) if isinstance(pattern, str) else pattern
        for i in range(self.body_start if start is None else start, self.n if end is None else end):
            m = rx.search(self.lines[i])
            if m:
                return i, m
        return None

    def last(self, pattern: str | re.Pattern, start: int | None = None, end: int | None = None):
        rx = re.compile(pattern) if isinstance(pattern, str) else pattern
        lo = self.body_start if start is None else start
        for i in range((self.n if end is None else end) - 1, lo - 1, -1):
            m = rx.search(self.lines[i])
            if m:
                return i, m
        return None

    # FieldValue constructors ------------------------------------------------------
    def at(self, idx: int, value: Any, origin: str = "output_line", unit: str | None = None) -> FieldValue:
        fv = {"value": value, "origin": origin, "line": idx + 1, "quote": self.lines[idx].strip()}
        if unit:
            fv["unit"] = unit
        return fv

    def missing(self, value: Any = None, note: str = "", searched: str | None = None) -> FieldValue:
        return {"value": value, "origin": "not_found",
                "searched": searched or f"lines {self.body_start + 1}-{self.n}", "note": note}

    def keyword(self, predicate: Callable[[str], bool]) -> tuple[int, str] | None:
        """First keyword-line token satisfying ``predicate`` -> (0-based line, token)."""
        for idx, tokens in (self.echo.keyword_lines if self.echo else []):
            for tok in tokens:
                if predicate(tok):
                    return idx, tok
        return None


def _float(m: re.Match, group: int = 1) -> float:
    return float(m.group(group))


# field extractors --------------------------------------------------------------------

def _program(o: _Out, fp: dict) -> None:
    hit = o.first(r"Program Version (\d+\.\d+\.\d+)", start=0)
    fp["program.version"] = o.at(hit[0], hit[1].group(1)) if hit else o.missing(note="no 'Program Version' line")


def _termination(o: _Out, fp: dict) -> None:
    hit = o.last(r"\*\*\*\*ORCA TERMINATED NORMALLY\*\*\*\*")
    fp["termination.normal"] = (o.at(hit[0], True) if hit else
                                o.missing(False, note="no normal-termination line: job crashed, was cut off or is still running",
                                          searched=f"lines 1-{o.n} (end of file)"))


def _job(o: _Out, fp: dict) -> None:
    found: dict[str, int] = {}
    for idx, tokens in (o.echo.keyword_lines if o.echo else []):
        for tok in tokens:
            kind = JOB_TOKENS.get(tok.casefold())
            if kind and kind not in found:
                found[kind] = idx
    if not found:
        fp["job.type"] = {"value": "SP", "origin": "version_default",
                          "note": "no job keyword in the input echo; ORCA's default job is a single point"}
        fp["geometry.optimization"] = {"value": "not_requested", "origin": "version_default",
                                       "note": "no optimisation keyword in the input echo"}
        return
    freq = "NumFreq" if "NumFreq" in found else ("Freq" if "Freq" in found else None)
    parts = [p for p in ("Opt", freq) if p and p in found] or ["SP"]
    first_idx = min(found[p] for p in parts) if parts != ["SP"] else found["SP"]
    fp["job.type"] = o.at(first_idx, "+".join(parts), origin="input_echo")

    if "Opt" not in found:
        fp["geometry.optimization"] = o.at(first_idx, "not_requested", origin="input_echo")
        return
    conv = o.last(r"THE OPTIMIZATION HAS CONVERGED")
    fail = o.last(r"(?i)optimization did not converge")
    if fail and (not conv or fail[0] > conv[0]):
        fp["geometry.optimization"] = o.at(fail[0], "not_converged")
    elif conv:
        fp["geometry.optimization"] = o.at(conv[0], "converged")
    else:
        fp["geometry.optimization"] = o.missing(note="optimisation requested but no convergence message found")


def _final_energy_index(o: _Out) -> int | None:
    hit = o.last(r"^FINAL SINGLE POINT ENERGY\s+(-?\d+\.\d+)")
    return hit[0] if hit else None


def _scf(o: _Out, fp: dict) -> None:
    e_idx = _final_energy_index(o)
    hit = o.last(r"SCF (NOT )?CONVERGED AFTER\s+\d+\s+CYCLES", end=(e_idx + 1) if e_idx is not None else None)
    if hit:
        fp["scf.converged"] = o.at(hit[0], hit[1].group(1) is None)
    else:
        fp["scf.converged"] = o.missing(note="no SCF convergence line before the final energy")
    kw = o.keyword(lambda t: t.casefold() in SCF_LEVELS)
    fp["scf.convergence_level"] = (o.at(kw[0], next(k for k in ("LooseSCF", "NormalSCF", "StrongSCF", "TightSCF",
                                                              "VeryTightSCF", "ExtremeSCF", "SloppySCF")
                                                    if k.casefold() == kw[1].casefold()), origin="input_echo")
                                   if kw else o.missing(note="no SCF convergence keyword; ORCA default applies"))


def _state(o: _Out, fp: dict) -> None:
    c = o.first(r"^\s*Total Charge\s+Charge\s+\.+\s+(-?\d+)")
    m = o.first(r"^\s*Multiplicity\s+Mult\s+\.+\s+(\d+)")
    fp["molecule.charge"] = o.at(c[0], int(c[1].group(1))) if c else o.missing(note="no 'Total Charge' line")
    fp["molecule.multiplicity"] = o.at(m[0], int(m[1].group(1))) if m else o.missing(note="no 'Multiplicity Mult' line")


def _method(o: _Out, fp: dict) -> None:
    xc = o.first(r"^\s*Exchange Functional\s+Exchange\s+\.+\s+(\S+)")
    hf = o.first(r"^\s*Ab initio Hamiltonian\s+Method\s+\.+\s+Hartree-Fock")
    if xc:
        fp["method.hamiltonian"] = o.at(xc[0], "DFT")
    elif hf:
        fp["method.hamiltonian"] = o.at(hf[0], "HF")
    else:
        fp["method.hamiltonian"] = o.missing(note="neither a functional block nor a Hartree-Fock Hamiltonian line")
    kw = o.keyword(lambda t: t.casefold() in FUNCTIONALS)
    if kw:
        fp["method.functional"] = o.at(kw[0], FUNCTIONALS[kw[1].casefold()], origin="input_echo")
    else:
        fp["method.functional"] = o.missing(None if xc else "none",
                                            note="no recognised functional keyword in the input echo")


def _basis(o: _Out, fp: dict) -> None:
    hit = o.first(r"^Your calculation utilizes the basis:\s*(\S+)", start=0)
    fp["basis.orbital"] = o.at(hit[0], hit[1].group(1)) if hit else o.missing(note="no basis line")
    aux = o.first(r"^Your calculation utilizes the auxiliary basis:\s*(\S+)", start=0)
    fp["basis.auxiliary"] = (o.at(aux[0], aux[1].group(1)) if aux else
                             o.missing(note="no auxiliary basis line"))


def _approx(o: _Out, fp: dict) -> None:
    cosx = o.first(r"RIJ-COSX \(HFX calculated with COS-X\)\)\.+\s*on")
    rij = o.first(r"RI-approximation to the Coulomb term is turned on")
    if cosx:
        fp["approx.ri"] = o.at(cosx[0], "RIJCOSX")
    elif rij:
        fp["approx.ri"] = o.at(rij[0], "RIJ")
    else:
        kw = o.keyword(lambda t: t.casefold() == "nori")
        fp["approx.ri"] = (o.at(kw[0], "none", origin="input_echo") if kw else
                           o.missing(note="the output prints no RI/COSX setting and the input does not switch it off"))


def _grid(o: _Out, fp: dict) -> None:
    sec = o.first(r"^DFT GRID GENERATION")
    hit = o.first(r"AngularGrid\s+\.\.\.\s+(.+?)\s*$", start=sec[0], end=min(sec[0] + 15, o.n)) if sec else None
    fp["grid.angular_max"] = (o.at(hit[0], hit[1].group(1)) if hit else
                              o.missing(note="no DFT GRID GENERATION section"))


def _dispersion(o: _Out, fp: dict) -> None:
    sec = o.first(r"DFT DISPERSION CORRECTION")
    if sec:
        window = range(sec[0], min(sec[0] + 12, o.n))
        text = {i: o.lines[i] for i in window}
        for i, ln in text.items():
            if "Becke-Johnson" in ln or re.search(r"USING\s+BJ", ln, re.IGNORECASE):
                fp["dispersion"] = o.at(i, "D3BJ")
                return
            if re.search(r"USING zero damping", ln, re.IGNORECASE):
                fp["dispersion"] = o.at(i, "D3ZERO")
                return
            if "DFTD4" in ln or re.search(r"\bD4\b", ln):
                fp["dispersion"] = o.at(i, "D4")
                return
        fp["dispersion"] = o.at(sec[0], "unrecognised")
        return
    requested = o.keyword(lambda t: bool(DISPERSION_TOKEN.match(t)))
    fp["dispersion"] = o.missing(None if requested else "none",
                                 note="no dispersion block printed" + ("" if requested else
                                                                       "; keyword line has no dispersion"))


def _solvation(o: _Out, fp: dict) -> None:
    keys = ("solvation.model", "solvation.epsilon_function", "solvation.solvent", "solvation.epsilon", "solvation.refrac")
    header = o.first(r"^CPCM SOLVATION MODEL")
    if not header:
        requested = o.keyword(lambda t: bool(SOLVATION_TOKEN.match(t))) or (
            o.echo and re.search(r"^\s*%(cpcm|smd)", o.echo.block_text, re.MULTILINE))
        for k in keys:
            fp[k] = o.missing(None if requested else ("none" if k == "solvation.model" else None),
                              note="no CPCM block" + ("" if requested else "; no solvation requested in the input echo"))
        return
    smd = o.first(r"^SMD-CDS solvent descriptors:")
    fp["solvation.model"] = o.at(smd[0], "SMD") if smd else o.at(header[0], "CPCM")
    end = min(header[0] + 40, o.n)
    pats = {
        "solvation.epsilon_function": (r"^\s*Epsilon function type\s+\.\.\.\s+(\S+)", str),
        "solvation.solvent": (r"^Solvent:\s+\.\.\.\s+(.+?)\s*$", str),
        "solvation.epsilon": (r"^\s*Epsilon\s+\.\.\.\s+(-?\d+\.\d+)", float),
        "solvation.refrac": (r"^\s*Refrac\s+\.\.\.\s+(-?\d+\.\d+)", float),
    }
    for key, (pat, conv) in pats.items():
        hit = o.first(pat, start=header[0], end=end)
        fp[key] = o.at(hit[0], conv(hit[1].group(1))) if hit else o.missing(
            note="not printed in the CPCM block", searched=f"lines {header[0] + 1}-{end}")


def _energies(o: _Out, fp: dict) -> None:
    e = o.last(r"^FINAL SINGLE POINT ENERGY\s+(-?\d+\.\d+)")
    fp["energy.E_final"] = o.at(e[0], _float(e[1]), unit="Eh") if e else o.missing(note="no final single point energy")
    cds = o.last(r"^SMD CDS \(Gcds\)\s+:\s+(-?\d+\.\d+) Eh")
    if cds:
        fp["energy.smd_cds"] = o.at(cds[0], _float(cds[1]), unit="Eh")
    g = o.last(r"^Final Gibbs free energy\s+\.\.\.\s+(-?\d+\.\d+) Eh")
    gm = o.last(r"^G-E\(el\)\s+\.\.\.\s+(-?\d+\.\d+) Eh")
    note = "no thermochemistry block"
    fp["energy.G"] = o.at(g[0], _float(g[1]), unit="Eh") if g else o.missing(note=note)
    fp["energy.G_minus_Eel"] = o.at(gm[0], _float(gm[1]), unit="Eh") if gm else o.missing(note=note)
    fp["thermo.program"] = o.at(g[0], "ORCA") if g else o.missing(note=note)


def _frequencies(o: _Out, fp: dict) -> None:
    num = o.first(r"ORCA NUMERICAL FREQUENCIES")
    ana = o.first(r"^SCF Hessian\s+\.\.\.\s+YES")
    if num:
        fp["thermo.hessian_method"] = o.at(num[0], "numerical")
    elif ana:
        fp["thermo.hessian_method"] = o.at(ana[0], "analytic")
    else:
        fp["thermo.hessian_method"] = o.missing(note="no frequency calculation found")

    block = o.last(r"^VIBRATIONAL FREQUENCIES")
    if not block:
        for k in ("stationary_point.n_imaginary", "stationary_point.lowest_mode_cm"):
            fp[k] = o.missing(note="no VIBRATIONAL FREQUENCIES block")
        return
    modes: list[tuple[int, float]] = []
    rx = re.compile(r"^\s*\d+:\s+(-?\d+\.\d+)\s+cm\*\*-1")
    started = False
    for i in range(block[0] + 1, o.n):
        m = rx.match(o.lines[i])
        if m:
            started = True
            modes.append((i, float(m.group(1))))
        elif started and o.lines[i].strip() == "":
            break
    nonzero = [(i, f) for i, f in modes if f != 0.0]
    imaginary = [(i, f) for i, f in nonzero if f < 0]
    if not nonzero:
        for k in ("stationary_point.n_imaginary", "stationary_point.lowest_mode_cm"):
            fp[k] = o.missing(note="frequency block has no non-zero modes", searched=f"from line {block[0] + 1}")
        return
    lowest = min(nonzero, key=lambda t: t[1])
    fp["stationary_point.lowest_mode_cm"] = o.at(lowest[0], lowest[1])
    fp["stationary_point.n_imaginary"] = o.at(imaginary[0][0] if imaginary else lowest[0], len(imaginary))


def _thermo(o: _Out, fp: dict) -> None:
    t = o.last(r"^Temperature\s+\.\.\.\s+(-?\d+\.\d+) K")
    p = o.last(r"^Pressure\s+\.\.\.\s+(-?\d+\.\d+) atm")
    s = o.last(r"Vibrational entropy computed according to the QRRHO of S\. Grimme")
    note = "no thermochemistry block"
    fp["thermo.temperature_K"] = o.at(t[0], _float(t[1])) if t else o.missing(note=note)
    fp["thermo.pressure_atm"] = o.at(p[0], _float(p[1])) if p else o.missing(note=note)
    if s:
        fp["thermo.entropy_model"] = o.at(s[0], "QRRHO-Grimme")
    else:
        fp["thermo.entropy_model"] = o.missing(note=note if not t else "thermochemistry printed without a QRRHO note")


EXTRACTORS = (_program, _termination, _job, _scf, _state, _method, _basis, _approx, _grid,
              _dispersion, _solvation, _energies, _frequencies, _thermo)


def read_orca(path: Path) -> dict[str, FieldValue]:
    """Read one ORCA text output into a protocol fingerprint."""
    o = _Out(Path(path))
    fp: dict[str, FieldValue] = {}
    for extract in EXTRACTORS:
        extract(o, fp)
    return fp
