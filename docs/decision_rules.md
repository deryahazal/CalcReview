# Decision rules (draft v0.1)

How CalcReview turns protocol fingerprints ([fingerprint.md](fingerprint.md))
and a study definition into one decision per record. Implemented in
`src/calcreview/rules.py`; every rule below has a unit test in
`tests/test_rules.py`, and the whole engine is checked against the golden
cases in `tests/test_engine_on_golden.py`.

## 1. Which fields must agree: purpose table

A record is compared with the reference on the **fixed fields** of the study.
The defaults come from `purpose` and `target`; `allowed_to_vary` in the study
removes fields from the fixed set.

| Field group | Fields | `conformer_ranking` | `solvent_effect` | `protocol_review` |
|---|---|---|---|---|
| Program | `program.version`, `scf.convergence_level` | fixed | fixed | — |
| Electronic state | `molecule.charge`, `molecule.multiplicity` | fixed | fixed | — |
| Electronic protocol | `method.hamiltonian`, `method.functional`, `basis.orbital`, `dispersion`, `approx.ri`, `basis.auxiliary`, `grid.angular_max` | fixed | fixed | — |
| Solvation | `solvation.model`, `solvation.epsilon_function`, `solvation.solvent`, `solvation.epsilon`, `solvation.refrac` | fixed | **free** | — |
| Thermochemistry (target G only) | `thermo.hessian_method`, `thermo.temperature_K`, `thermo.pressure_atm`, `thermo.entropy_model`, `thermo.program` | fixed | fixed | — |

- `job.type` is never compared: an `Opt+Freq` job and a `Freq` job on an
  optimised geometry can both provide a valid G. What a target needs is
  checked by the requirements in §3 instead.
- `program.version` and `scf.convergence_level` are fixed by default because
  defaults change between versions. This is conservative; a study can allow
  them to vary.
- `protocol_review` fixes nothing and ranks nothing: every record is
  `not_applicable`, no relative energy and no Boltzmann weight is produced.
  It only shows the fingerprints side by side.

## 2. Comparing one field

| Reference | Record | Result |
|---|---|---|
| value | equal value | ok |
| value | different value | **mismatch** |
| value | not found | **insufficient evidence** |
| not found | value | **insufficient evidence** |
| not found | not found, same inferred value | ok, marked *unverified* in the report |
| not found | not found, different inferred value | **insufficient evidence** |

Strings compare case-insensitively after trimming. Numbers compare with a
relative tolerance of 1e-6. A field key absent from a fingerprint counts as
"not found".

## 3. Requirements for the target

These are checked on every record, independent of the reference.

| Requirement | Applies to | Failing value | Missing value |
|---|---|---|---|
| `termination.normal` is true | E, G | mismatch | insufficient evidence |
| `scf.converged` is true | E, G | mismatch | insufficient evidence |
| `geometry.optimization` is not `not_converged` | E, G | mismatch | — (not required) |
| `energy.E_final` present | E | — | insufficient evidence |
| `energy.G` present | G | — | insufficient evidence |
| `stationary_point.n_imaginary` is 0 | G; E when frequencies are printed; both only when `minimum_required` (default true) | mismatch | insufficient evidence (G) |
| `geometry.optimization` is `converged` | E without printed frequencies, when `minimum_required` | — | insufficient evidence |

**Evidence of a minimum.** With `minimum_required` (the default), every ranked
record must show in its own file that its geometry is a minimum:

- target G: a frequency calculation with no imaginary mode. A `Freq` job on a
  geometry optimised in an earlier job qualifies.
- target E: a frequency calculation with no imaginary mode, or, if the file
  prints no frequencies, a converged optimisation. A single point carries
  neither, because its output cannot show where the geometry came from. In the
  ethanediol series, a single point on the unoptimised start geometry of
  conformer D would otherwise be ranked 4.75 kJ/mol too high.

A study that compares single points on a fixed geometry on purpose (for
example solvation energies of one structure) sets `minimum_required: false`.
Known gap: a `Freq` job on a non-stationary geometry can show no imaginary
mode; linking a record to the optimisation that produced its geometry
(`geometry_from`) is planned for v1.

An explicit failure (the output shows the condition is not met) is a
**mismatch**. Missing information is **insufficient evidence**. The output
never fills a missing G from E, and a missing solvation block is never read
as "gas phase" unless the input echo also requests nothing.

## 4. Combining findings (precedence)

1. A record whose file content (SHA-256) is identical to an earlier record in
   the study is `not_applicable` with reason `record.duplicate`. It gets no
   relative energy and no Boltzmann weight, so a conformer cannot be counted
   twice. Renaming a file therefore never changes a decision.
2. Otherwise, if any finding is a mismatch, the decision is **mismatch**.
3. Otherwise, if any finding is insufficient evidence, the decision is
   **insufficient evidence**.
4. Otherwise the record is **eligible**.

`reason_fields` lists **all** failing fields of the record (mismatch and
insufficient evidence together), so the report can show every problem at
once. The decision itself follows the precedence above.

## 5. Reference

- A named reference must be one of the records (schema-checked).
- If the named reference is not eligible, the result carries
  `reference_error: reference_not_eligible`. Decisions are still reported for
  every record, but **no** relative energy is computed; CalcReview never
  switches to another reference on its own.
- `lowest_eligible` picks the eligible record with the lowest target energy.
  A tie (|ΔE| < 1e-8 Eh) is resolved by the order of the records in the study,
  and the tie is noted. If no record is eligible the result carries
  `reference_error: no_eligible_record`.
- The reference compares with itself as eligible only if it passes all
  requirements in §3.

## 6. Relative energies and Boltzmann weights

- Relative energies are computed only for eligible records, from unrounded
  hartree values, ΔE = (E_i − E_ref) × 2625.499639 kJ/mol.
- Boltzmann weights use only eligible records, at `thermo.temperature_K`
  (default 298.15 K). Records that are not eligible get `null`, and are absent
  from the denominator.
