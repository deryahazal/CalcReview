"""Unit conversion, relative energies and Boltzmann weights.

All inputs are full-precision energies in hartree. Nothing here rounds;
rounding happens only in the report layer.
"""

from __future__ import annotations

import math

KJ_PER_MOL_PER_HARTREE = 2625.499639  # CODATA 2018: E_h * N_A = 2625.4996394799 kJ/mol
GAS_CONSTANT_KJ = 8.314462618e-3  # kJ/(mol K), exact SI value
DEFAULT_TEMPERATURE_K = 298.15


def relative_energies(values_hartree: dict[str, float | None], reference: str) -> dict[str, float | None]:
    """Relative energies in kJ/mol with respect to ``reference``.

    A record whose value is ``None`` stays ``None``: nothing is filled from
    another energy type. If the reference itself has no value, every entry is
    ``None`` rather than silently switching to another reference.
    """
    if reference not in values_hartree:
        raise KeyError(f"reference {reference!r} is not among the records")
    ref = values_hartree[reference]
    if ref is None:
        return {key: None for key in values_hartree}
    return {
        key: None if value is None else (value - ref) * KJ_PER_MOL_PER_HARTREE
        for key, value in values_hartree.items()
    }


def boltzmann_weights(values_hartree: dict[str, float], temperature_k: float = DEFAULT_TEMPERATURE_K) -> dict[str, float]:
    """Boltzmann weights of the given records at ``temperature_k``.

    Callers pass only eligible records; excluded records get no weight at all
    (they are neither in the numerator nor in the denominator).
    """
    if not values_hartree:
        return {}
    if temperature_k <= 0:
        raise ValueError("temperature must be positive")
    lowest = min(values_hartree.values())
    rt = GAS_CONSTANT_KJ * temperature_k
    factors = {k: math.exp(-(v - lowest) * KJ_PER_MOL_PER_HARTREE / rt) for k, v in values_hartree.items()}
    total = sum(factors.values())
    return {k: f / total for k, f in factors.items()}
