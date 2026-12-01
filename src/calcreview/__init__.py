"""CalcReview: auditable relative-energy tables from ORCA outputs.

``audit`` reads ORCA outputs (``read_orca``), applies the decision rules
(``rules.evaluate``) and returns one decision per record. ``review`` does the
same and keeps everything the report needs; ``calcreview audit`` on the command
line writes the report.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .energies import KJ_PER_MOL_PER_HARTREE, boltzmann_weights, relative_energies
from .reader import read_orca
from .rules import evaluate
from .study import StudyError, load_study, study_problems

__version__ = "0.1.0"

DECISIONS = ("eligible", "mismatch", "insufficient_evidence", "not_applicable")

__all__ = [
    "DECISIONS", "KJ_PER_MOL_PER_HARTREE", "Review", "StudyError", "audit", "boltzmann_weights",
    "evaluate", "load_study", "read_orca", "relative_energies", "review", "study_problems",
]


@dataclass
class Review:
    """Everything one audit produced: the decisions and the evidence behind them."""

    study: dict[str, Any]
    result: dict[str, Any]
    fingerprints: dict[str, dict[str, Any]]
    sha256: dict[str, str]
    sizes: dict[str, int]
    read_errors: dict[str, str] = field(default_factory=dict)


def review(files: list[Path], study: dict[str, Any]) -> Review:
    """Audit ORCA outputs and keep fingerprints, hashes and read errors.

    ``files`` are given in the order of ``study["records"]``. A file that cannot
    be read does not stop the others: it gets an empty fingerprint, so every
    required field is missing and the record is reported as insufficient
    evidence, with the error kept in ``read_errors``.
    """
    ids = [r["id"] for r in study["records"]]
    if len(ids) != len(files):
        raise ValueError("one file per study record is required")
    fingerprints: dict[str, dict[str, Any]] = {}
    hashes: dict[str, str] = {}
    sizes: dict[str, int] = {}
    errors: dict[str, str] = {}
    for rid, f in zip(ids, files):
        data = Path(f).read_bytes()
        hashes[rid] = hashlib.sha256(data).hexdigest()
        sizes[rid] = len(data)
        try:
            fingerprints[rid] = read_orca(Path(f))
        except Exception as exc:  # noqa: BLE001 - one unreadable file must not stop the series
            fingerprints[rid] = {}
            errors[rid] = f"{type(exc).__name__}: {exc}"
    result = evaluate(fingerprints, study, hashes)
    return Review(study=study, result=result, fingerprints=fingerprints, sha256=hashes,
                  sizes=sizes, read_errors=errors)


def audit(files: list[Path], study: dict[str, Any]) -> dict[str, Any]:
    """Audit ORCA outputs against a study definition.

    ``files`` are given in the order of ``study["records"]``. Returns::

        {"records": {"<id>": {"decision": "eligible" | "mismatch" | ...,
                              "reason_fields": [...],
                              "relative_energy_kj_mol": float | None,
                              "boltzmann_weight": float | None,
                              "evidence": [{"file", "line", ...}]}},
         "reference": "<id>" | None,
         "reference_error": ...  # only when set}
    """
    return review(files, study).result
