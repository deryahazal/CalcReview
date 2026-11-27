"""Second-source check: compare reader values with cclib's parse of the same file.

The reader is the only source of evidence lines; cclib is an independent
numeric source. A disagreement beyond the tolerance means the value goes to
review instead of being trusted (plan section 6, "Birim kararı").

Unit trap (found 2026-11-28): cclib 1.9rc2 stores ``scfenergies`` in eV using
1 Eh = 27.21138505 eV (CODATA 2010). Converting back with the CODATA 2018
value (27.211386245988) shifts every energy by a relative 4.4e-8, i.e.
1.7e-5 Eh (0.044 kJ/mol) for a -382 Eh molecule. The back-conversion must use
cclib's own factor; ORCA's printed hartree value is the reference.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

CCLIB_EV_PER_HARTREE = 27.21138505  # the factor cclib 1.9rc2 uses (CODATA 2010)
TOLERANCE_HARTREE = 1e-6


def cclib_discrepancies(path: Path, fingerprint: dict[str, dict[str, Any]],
                        tol: float = TOLERANCE_HARTREE) -> list[dict[str, Any]]:
    """List fields where cclib disagrees with the reader (empty list = agreement).

    Returns ``[{"field", "reader", "cclib", "note"}]``. If cclib cannot parse the
    file, one entry with field ``"cclib"`` explains why; that is not an error of
    the reader but means the value has only one source.
    """
    try:
        import cclib  # noqa: PLC0415 - optional at import time
        logging.getLogger("cclib").setLevel(logging.CRITICAL)
        data = cclib.io.ccread(str(path))
    except Exception as exc:  # noqa: BLE001
        return [{"field": "cclib", "reader": None, "cclib": None, "note": f"cclib could not parse: {exc!r}"}]
    if data is None:
        return [{"field": "cclib", "reader": None, "cclib": None, "note": "cclib returned no data"}]

    out = []

    def check(field: str, cclib_value: float | None, note: str) -> None:
        fv = fingerprint.get(field) or {}
        reader_value = fv.get("value") if fv.get("origin") != "not_found" else None
        if reader_value is None and cclib_value is None:
            return
        if reader_value is None or cclib_value is None or abs(reader_value - cclib_value) > tol:
            out.append({"field": field, "reader": reader_value, "cclib": cclib_value, "note": note})

    try:
        from cclib.parser.utils import convertor  # noqa: PLC0415
        to_hartree = lambda ev: convertor(ev, "eV", "hartree")  # noqa: E731
    except ImportError:  # pragma: no cover - older cclib layouts
        to_hartree = lambda ev: ev / CCLIB_EV_PER_HARTREE  # noqa: E731
    scf = getattr(data, "scfenergies", None)
    check("energy.E_final", None if scf is None else float(to_hartree(float(scf[-1]))),
          "cclib scfenergies[-1] (eV) converted back with cclib's own factor")
    g = getattr(data, "freeenergy", None)
    check("energy.G", None if g is None else float(g), "cclib freeenergy (hartree)")
    return out
