"""CalcReview: auditable relative-energy tables from ORCA outputs.

Status: reader (``read_orca``), decision engine (``rules.evaluate``) and energy
helpers work end to end through ``audit``. The report and CLI are not written yet.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

from .energies import KJ_PER_MOL_PER_HARTREE, boltzmann_weights, relative_energies
from .reader import read_orca
from .rules import evaluate

__version__ = "0.0.1"

DECISIONS = ("eligible", "mismatch", "insufficient_evidence", "not_applicable")

__all__ = [
    "DECISIONS", "KJ_PER_MOL_PER_HARTREE", "audit", "boltzmann_weights", "evaluate",
    "read_orca", "relative_energies",
]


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
    ids = [r["id"] for r in study["records"]]
    if len(ids) != len(files):
        raise ValueError("one file per study record is required")
    fingerprints = {rid: read_orca(Path(f)) for rid, f in zip(ids, files)}
    hashes = {rid: hashlib.sha256(Path(f).read_bytes()).hexdigest() for rid, f in zip(ids, files)}
    return evaluate(fingerprints, study, hashes)
