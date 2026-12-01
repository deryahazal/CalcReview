# CalcReview

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24711507.svg)](https://doi.org/10.5281/zenodo.24711507)

Auditable relative-energy tables from ORCA outputs.

## Abstract

CalcReview examines a set of ORCA outputs before their energies are compared.
For every record it extracts the computational protocol (method, basis set,
dispersion, integral approximations, grid, solvation model, Hessian method and
thermochemistry settings), ties each value to its source line, and decides
whether the record may enter a relative-energy ranking for the declared
purpose. Excluded records are reported with the fields and lines responsible.

## Context

I have found in my chemistry and chemical engineering work that the conditions
under which a value was measured or computed matter as much as the value itself.
CalcReview carries that principle to quantum-chemical energy tables, so that a table
prepared by one researcher can be checked by another from the source files.

## Motivation

Protocol differences that alter relative energies often leave no trace in the
final table. In our tests, a change of dielectric function shifted ΔE by
1.56 kJ/mol, a numerical instead of an analytic Hessian shifted ΔG by
1.73 kJ/mol, and a single point on an unoptimised geometry was ranked
4.75 kJ/mol too high. GoodVibes 4.4.0 (`--check`) reported neither of the
first two differences.

## Usage

```powershell
python -m pip install -e .
python scripts/fetch_samples.py
calcreview audit data/external --study examples/study.example.yml --out review
```

`fetch_samples.py` downloads the ORCA reference outputs used by the example
and the tests from the cclib repository and verifies their SHA-256 hashes.

The study file names the output files, the purpose, the energy to compare
(E or G) and the reference record; see
[study.schema.json](src/calcreview/schemas/study.schema.json) and
[docs/decision_rules.md](docs/decision_rules.md). The output folder receives:

| File | Content |
|---|---|
| `report.html` | Single-file report: relative energies, the reason for every excluded record with its source lines, and the protocol fingerprints side by side |
| `energies.csv` | Raw and relative energies and Boltzmann weights at full precision |
| `findings.json` | Decisions, failing fields and the evidence for each value |
| `run.json` | CalcReview version and the SHA-256 of every input file |
| `study.yml` | A copy of the study definition |

The exit code is 0 when every record can be used as declared, 1 when a record
is excluded or the reference cannot be used, and 2 when the audit could not
run. An existing report is replaced only with `--overwrite`.

From Python, `calcreview.audit(files, study)` returns the same decisions.

## Status

Reads ORCA text outputs; verified on ORCA 6.0.1 and 6.1.1. The decision rules
are tested on hand-read golden cases and on a series of real ORCA 6.1.1
calculations of 1,2-ethanediol conformers
([data/series/ethanediol](data/series/ethanediol/README.md)).

## Citation

See [CITATION.cff](CITATION.cff). Archived on Zenodo as
[doi:10.5281/zenodo.24711507](https://doi.org/10.5281/zenodo.24711507).

## License

BSD-3-Clause.
