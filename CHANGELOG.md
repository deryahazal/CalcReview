# Changelog

The tool was developed intermittently over an extended period before its first
public release; the public history of this repository begins with the code
prepared for that release.

## 0.1.2 (2026-12-01)

- README: a short Context section on the research that led to the tool.

## 0.1.1 (2026-12-01)

- Commands in the documentation, script usage text and messages use `python` instead of the Windows `py` launcher,
  so they run unchanged on every platform.
- CITATION.cff lists only the concept DOI, which always resolves to the latest archived version.
- The changelog describes how the tool was developed before its first public release.

## 0.1.0 (2026-12-01)

First release.

- `calcreview audit OUTPUTS --study STUDY.yml --out DIR`: audits a folder of ORCA
  outputs and writes `report.html`, `energies.csv`, `findings.json`, `run.json` and a
  copy of the study. Exit code 0 when every record can be used, 1 when a record is
  excluded or the reference is unusable, 2 when the audit could not run. An existing
  report is replaced only with `--overwrite`.
- Single-file HTML report: summary, relative energies with a decision filter, the
  reason for every excluded record with the source lines on both sides, protocol
  fingerprints side by side (with the declared protocol when the study gives one),
  input file hashes, method and limitations. No external files; no absolute paths.
- Study files are checked against the schema before any output is read, and every
  problem is listed. A named reference must be one of the records; record ids must be
  unique.
- A file that cannot be read no longer stops the series: it is reported as
  insufficient evidence with the error.
- `evaluate` also returns the failing status of each field, the record a duplicate
  repeats, and the record whose protocol the others are compared with.
- The study schema moved into the package (`src/calcreview/schemas/`).
- Reader for ORCA 6.0 and 6.1 text outputs, decision engine and energy helpers, tested
  on golden cases and on the ethanediol conformer series.
