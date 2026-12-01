"""Decision rules: fingerprints + study -> one decision per record.

The specification lives in docs/decision_rules.md; section numbers below
refer to it. A fingerprint is a mapping ``field -> FieldValue`` where a
FieldValue is a dict with at least ``value`` and ``origin`` (``origin ==
"not_found"`` marks a value that the output does not print). This is the same
shape as tests/golden/files/*.json, so the engine is also tested on hand-read
fingerprints, independently of the ORCA reader.
"""

from __future__ import annotations

import math
from typing import Any, Iterable, Mapping

from .energies import DEFAULT_TEMPERATURE_K, boltzmann_weights, relative_energies

Fingerprint = Mapping[str, Mapping[str, Any]]

OK, MISMATCH, INSUFFICIENT = "ok", "mismatch", "insufficient_evidence"
ELIGIBLE, NOT_APPLICABLE = "eligible", "not_applicable"
DUPLICATE_REASON = "record.duplicate"

PROGRAM_FIELDS = ("program.version", "scf.convergence_level")
STATE_FIELDS = ("molecule.charge", "molecule.multiplicity")
ELECTRONIC_FIELDS = ("method.hamiltonian", "method.functional", "basis.orbital", "dispersion",
                     "approx.ri", "basis.auxiliary", "grid.angular_max")
SOLVATION_FIELDS = ("solvation.model", "solvation.epsilon_function", "solvation.solvent",
                    "solvation.epsilon", "solvation.refrac")
THERMO_FIELDS = ("thermo.hessian_method", "thermo.temperature_K", "thermo.pressure_atm",
                 "thermo.entropy_model", "thermo.program")

TARGET_ENERGY_FIELD = {"E": "energy.E_final", "G": "energy.G"}
TIE_TOLERANCE_HARTREE = 1e-8
REL_TOL = 1e-6


# §1 purpose table -------------------------------------------------------------

def fixed_fields(purpose: str, target: str, allowed_to_vary: Iterable[str] = ()) -> tuple[str, ...]:
    """Fields that must agree with the reference for this study."""
    if purpose == "protocol_review":
        return ()
    fields = list(PROGRAM_FIELDS + STATE_FIELDS + ELECTRONIC_FIELDS)
    if purpose == "conformer_ranking":
        fields += SOLVATION_FIELDS
    elif purpose != "solvent_effect":
        raise ValueError(f"unknown purpose {purpose!r}")
    if target == "G":
        fields += THERMO_FIELDS
    allowed = set(allowed_to_vary)
    return tuple(f for f in fields if f not in allowed)


# §2 comparing one field --------------------------------------------------------

def _present(fv: Mapping[str, Any] | None) -> bool:
    return fv is not None and fv.get("origin") != "not_found"


def _same(a: Any, b: Any) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return a is b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return math.isclose(a, b, rel_tol=REL_TOL, abs_tol=0.0) or a == b
    if isinstance(a, str) and isinstance(b, str):
        return a.strip().casefold() == b.strip().casefold()
    return a == b


def compare_field(reference: Mapping[str, Any] | None, record: Mapping[str, Any] | None) -> str:
    if _present(reference) and _present(record):
        return OK if _same(reference["value"], record["value"]) else MISMATCH
    if _present(reference) != _present(record):
        return INSUFFICIENT
    # both not found: consistent only if both carry the same inferred value
    ref_v = None if reference is None else reference.get("value")
    rec_v = None if record is None else record.get("value")
    if ref_v is not None and rec_v is not None and _same(ref_v, rec_v):
        return OK
    if ref_v is None and rec_v is None:
        return OK
    return INSUFFICIENT


# §3 requirements -----------------------------------------------------------------

def check_requirements(fp: Fingerprint, target: str, minimum_required: bool = True) -> dict[str, str]:
    """Failing requirements of one record: ``field -> mismatch | insufficient_evidence``."""
    failures: dict[str, str] = {}

    def must_be(field: str, expected: Any) -> None:
        fv = fp.get(field)
        if not _present(fv):
            failures[field] = INSUFFICIENT
        elif not _same(fv["value"], expected):
            failures[field] = MISMATCH

    must_be("termination.normal", True)
    must_be("scf.converged", True)
    opt = fp.get("geometry.optimization")
    if _present(opt) and _same(opt["value"], "not_converged"):
        failures["geometry.optimization"] = MISMATCH
    energy_field = TARGET_ENERGY_FIELD[target]
    if not _present(fp.get(energy_field)):
        failures[energy_field] = INSUFFICIENT
    if minimum_required:
        nimag = fp.get("stationary_point.n_imaginary")
        if target == "G" or _present(nimag):
            # G needs a frequency calculation anyway; for E a printed one must also show a minimum.
            must_be("stationary_point.n_imaginary", 0)
        elif not (_present(opt) and _same(opt["value"], "converged")):
            # E without frequencies: only a converged optimisation in the same file shows that the
            # geometry is a stationary point. A single point on an unknown geometry does not.
            failures.setdefault("geometry.optimization", INSUFFICIENT)
    return failures


# §4 precedence -------------------------------------------------------------------

def combine(findings: Mapping[str, str]) -> str:
    statuses = set(findings.values())
    if MISMATCH in statuses:
        return MISMATCH
    if INSUFFICIENT in statuses:
        return INSUFFICIENT
    return ELIGIBLE


# §5 reference ----------------------------------------------------------------------

def choose_reference(study_reference: str, decisions: Mapping[str, str],
                     energies: Mapping[str, float | None], order: list[str]) -> tuple[str | None, str | None, bool]:
    """Return (reference id or None, reference_error or None, tie_noted)."""
    if study_reference != "lowest_eligible":
        if decisions.get(study_reference) != ELIGIBLE:
            return None, "reference_not_eligible", False
        return study_reference, None, False
    candidates = [rid for rid in order if decisions.get(rid) == ELIGIBLE and energies.get(rid) is not None]
    if not candidates:
        return None, "no_eligible_record", False
    lowest = min(energies[rid] for rid in candidates)
    tied = [rid for rid in candidates if energies[rid] - lowest < TIE_TOLERANCE_HARTREE]
    return tied[0], None, len(tied) > 1


# whole study -----------------------------------------------------------------------

def evaluate(fingerprints: Mapping[str, Fingerprint], study: Mapping[str, Any],
             content_hashes: Mapping[str, str] | None = None) -> dict[str, Any]:
    """Apply §1-§6 to a study. ``fingerprints`` and ``content_hashes`` are keyed by record id."""
    order = [r["id"] for r in study["records"]]
    file_of = {r["id"]: r["file"] for r in study["records"]}
    target, purpose = study["target"], study["purpose"]
    content_hashes = content_hashes or {}
    records: dict[str, dict[str, Any]] = {}

    seen: dict[str, str] = {}
    duplicates: set[str] = set()
    for rid in order:
        digest = content_hashes.get(rid)
        if digest is not None and digest in seen:
            duplicates.add(rid)
        elif digest is not None:
            seen[digest] = rid

    if purpose == "protocol_review":
        for rid in order:
            records[rid] = {"decision": NOT_APPLICABLE,
                            "reason_fields": [DUPLICATE_REASON] if rid in duplicates else [],
                            "findings": {}, "relative_energy_kj_mol": None, "boltzmann_weight": None,
                            "evidence": []}
            if rid in duplicates:
                records[rid]["duplicate_of"] = seen[content_hashes[rid]]
        return {"records": records}

    fixed = fixed_fields(purpose, target, study.get("allowed_to_vary", ()))
    minimum_required = study.get("minimum_required", True)
    ref_id_declared = study["reference"]
    # For "lowest_eligible" the protocol baseline is the first record that passes its requirements.
    baseline = ref_id_declared if ref_id_declared != "lowest_eligible" else next(
        (rid for rid in order if rid not in duplicates
         and not check_requirements(fingerprints[rid], target, minimum_required)), order[0])

    decisions: dict[str, str] = {}
    for rid in order:
        fp = fingerprints[rid]
        if rid in duplicates:
            decisions[rid] = NOT_APPLICABLE
            records[rid] = {"decision": NOT_APPLICABLE, "reason_fields": [DUPLICATE_REASON], "findings": {},
                            "duplicate_of": seen[content_hashes[rid]], "evidence": []}
            continue
        findings = dict(check_requirements(fp, target, minimum_required))
        evidence: list[dict[str, Any]] = []

        def cite(owner: str, field: str) -> None:
            fv = fingerprints[owner].get(field)
            if _present(fv) and "line" in fv:
                item = {"record": owner, "file": file_of[owner], "field": field, "line": fv["line"]}
                if item not in evidence:
                    evidence.append(item)

        if rid != baseline:
            for field in fixed:
                status = compare_field(fingerprints[baseline].get(field), fp.get(field))
                if status != OK:
                    findings.setdefault(field, status)
                    cite(baseline, field)
                    cite(rid, field)
        for field, status in findings.items():
            if status == MISMATCH:
                cite(rid, field)
        decisions[rid] = combine(findings)
        records[rid] = {"decision": decisions[rid], "reason_fields": sorted(findings),
                        "findings": dict(sorted(findings.items())), "evidence": evidence}

    energy_field = TARGET_ENERGY_FIELD[target]
    energies = {rid: (fingerprints[rid].get(energy_field) or {}).get("value")
                if _present(fingerprints[rid].get(energy_field)) else None for rid in order}
    ref_id, ref_error, tie = choose_reference(ref_id_declared, decisions, energies, order)

    eligible_energies = {rid: energies[rid] for rid in order if decisions[rid] == ELIGIBLE}
    if ref_id is not None:
        rel = relative_energies(eligible_energies, ref_id)
    else:
        rel = {}
    temperature = (study.get("thermo") or {}).get("temperature_K", DEFAULT_TEMPERATURE_K)
    weights = boltzmann_weights(eligible_energies, temperature) if ref_id is not None else {}

    for rid in order:
        records[rid]["relative_energy_kj_mol"] = rel.get(rid)
        records[rid]["boltzmann_weight"] = weights.get(rid)

    # "baseline" is the record whose protocol the others were compared with.
    result: dict[str, Any] = {"records": records, "reference": ref_id, "baseline": baseline}
    if ref_error:
        result["reference_error"] = ref_error
    if tie:
        result["reference_tie"] = True
    return result
