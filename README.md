# CalcReview

> **Status: week 1 scaffold.** Test data, schemas and the rival comparison are in
> place; the audit pipeline itself is not implemented yet. The acceptance tests
> are red by design.

CalcReview builds an auditable comparison table from ORCA outputs. Declare
which calculations belong together and which energy you want to compare.
Inspect the source lines behind each value and see which runs qualify for a
relative-energy ranking.

## Why?

Existing tools already catch many problems. They still miss differences like
these, measured on real ORCA 6.0.1 files (`py scripts/rival_check.py`):

| Difference | Effect | GoodVibes 4.4.0 `--check` |
|---|---:|---|
| CPCM vs COSMO dielectric function, same epsilon, same input line | ΔE 1.56 kJ/mol | missed (reported as one model) |
| Analytic vs numerical Hessian, same geometry and method | ΔG 1.73 kJ/mol | missed (only "possible duplicate") |
| ORCA's printed G (quasi-RRHO) vs GoodVibes `G(T)` column (RRHO) | 2.50 kJ/mol | not explained in the output |
| Structure with a −244 cm⁻¹ imaginary mode in a minima ranking | Boltzmann weight 0.295 | no warning unless `--imag` is given |

Also: the latest stable cclib (1.8.1) crashes on all five reference files, and
AQME 2.0.1, which pins it, cannot read ORCA 6 outputs.

CalcReview does not recompute thermochemistry. *GoodVibes computes, CalcReview
audits.* Unlike CENSO, which builds a consistent protocol from the start,
CalcReview targets series that were assembled by hand.

## How it will work

```text
calcreview audit outputs/ --study study.yml --out review/
```

- Every record gets a **protocol fingerprint** (method, basis, dispersion,
  RI/COSX, grid, solvation incl. dielectric function, Hessian method,
  thermochemistry model, temperature, standard state), each value tied to its
  source line. See [docs/fingerprint.md](docs/fingerprint.md).
- The study file ([schemas/study.schema.json](schemas/study.schema.json))
  states the purpose. The same files can be correctly *eligible* for a solvent
  effect study and a *mismatch* for a conformer ranking.
- Each record gets one of `eligible`, `mismatch`, `insufficient_evidence`,
  `not_applicable`. Missing values are never filled from another energy type.

## Repository layout

| Path | Content |
|---|---|
| `scripts/fetch_samples.py` | Downloads pinned cclib reference files, builds synthetic variants, checks SHA-256. |
| `scripts/rival_check.py` | Reproduces the GoodVibes / cclib comparison. |
| `scripts/make_series_inputs.py` | Generates ORCA inputs for the ethanediol conformer series. |
| `tests/golden/files/` | Hand-read expected values with line numbers for each reference file. |
| `tests/golden/cases/` | Study definitions plus the decisions CalcReview must produce. |
| `data/series/ethanediol/` | The project's own conformer series (inputs now, outputs after the ORCA run). |

## Development

```powershell
py -m venv .venv
```

```powershell
.\.venv\Scripts\python -m pip install -e ".[dev]"
```

```powershell
.\.venv\Scripts\python scripts\fetch_samples.py
```

```powershell
.\.venv\Scripts\python -m pytest
```

`tests/test_golden_data.py` checks the test data itself and must stay green.
`tests/test_golden_decisions.py` and `tests/test_numeric.py` are the acceptance
tests and turn green as the pipeline is built.

Golden expectations are marked `reviewed_by_human: false` until the project's
chemist has checked them.

## Licence

BSD-3-Clause. Reference ORCA outputs are fetched from the cclib repository
(BSD-3-Clause) at a pinned commit and are not redistributed here.
