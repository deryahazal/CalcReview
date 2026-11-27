# CalcReview

> **Status: early development.** The decision engine
> ([docs/decision_rules.md](docs/decision_rules.md)) is implemented and
> reproduces every golden case on hand-read fingerprints. The ORCA reader is
> not written yet, so `calcreview audit` does not run end to end; tests that
> need the reader are red by design.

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
| `docs/decision_rules.md` | Purpose table, field comparison, requirements, precedence, reference and Boltzmann rules. |
| `src/calcreview/rules.py` | The decision engine implementing those rules. |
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

| Test file | What it checks | State |
|---|---|---|
| `test_golden_data.py` | the test data itself (schemas, quotes, hashes) | green |
| `test_rules.py`, `test_numeric.py` | each rule in `docs/decision_rules.md` | green |
| `test_engine_on_golden.py` | the engine on hand-read fingerprints vs. every golden case | green |
| `test_extraction.py` | the ORCA reader, field by field, vs. `tests/golden/files` | red (`needs_reader`) |
| `test_golden_decisions.py` | reader + engine end to end | red (`needs_reader`) |

Run only the parts that should be green:

```powershell
.\.venv\Scripts\python -m pytest -m "not needs_reader"
```

Golden expectations are marked `reviewed_by_human: false` until the project's
chemist has checked them.

## Licence

BSD-3-Clause. Reference ORCA outputs are fetched from the cclib repository
(BSD-3-Clause) at a pinned commit and are not redistributed here.
