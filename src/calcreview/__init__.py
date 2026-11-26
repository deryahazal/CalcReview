"""CalcReview: auditable relative-energy tables from ORCA outputs.

Status: week 1 scaffold. The public functions below define the interface the
golden acceptance tests are written against; they are not implemented yet.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

__version__ = "0.0.1"

KJ_PER_MOL_PER_HARTREE = 2625.499639  # CODATA 2018 hartree energy x Avogadro constant

DECISIONS = ("eligible", "mismatch", "insufficient_evidence", "not_applicable")


def relative_energies(values_hartree: dict[str, float | None], reference: str) -> dict[str, float | None]:
    """Return relative energies in kJ/mol with respect to ``reference``.

    Records whose value is ``None`` stay ``None``; nothing is filled from
    another energy type. Rounding is left to the report layer.
    """
    raise NotImplementedError("relative_energies: planned for week 5")


def audit(files: list[Path], study: dict[str, Any]) -> dict[str, Any]:
    """Audit ORCA outputs against a study definition.

    Returns a mapping with one entry per record id::

        {"records": {"<id>": {"decision": "eligible" | "mismatch" | ...,
                              "reason_fields": [...],
                              "relative_energy_kj_mol": float | None,
                              "boltzmann_weight": float | None}}}
    """
    raise NotImplementedError("audit: planned for weeks 3-5")
