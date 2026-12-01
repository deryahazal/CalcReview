"""Command line: ``calcreview audit OUTPUTS --study STUDY.yml --out DIR``.

Exit codes: 0 every record can be used as declared; 1 at least one record is
excluded or the reference is unusable (the report says why); 2 the run could
not be done (bad study file, missing output, existing report without
``--overwrite``).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__, review
from .report import DECISION_LABEL, exit_status, write_outputs
from .study import StudyError, load_study


def _error(message: str) -> int:
    print(f"calcreview: error: {message}", file=sys.stderr)
    return 2


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="calcreview",
                                description="Auditable relative-energy tables from ORCA outputs.")
    p.add_argument("--version", action="version", version=f"calcreview {__version__}")
    sub = p.add_subparsers(dest="command", required=True)
    a = sub.add_parser("audit", help="audit a folder of ORCA outputs against a study file and write a report",
                       description="Audit ORCA outputs against a study file. Writes report.html, energies.csv, "
                                   "findings.json, run.json and a copy of the study to the output folder.")
    a.add_argument("outputs", type=Path, help="folder with the ORCA output files named in the study")
    a.add_argument("--study", type=Path, required=True, help="study definition (YAML)")
    a.add_argument("--out", type=Path, default=Path("review"), help="output folder (default: review)")
    a.add_argument("--overwrite", action="store_true", help="replace an existing report in the output folder")
    return p


def _print_summary(rev) -> None:
    res, study = rev.result, rev.study
    decimals = study.get("decimals", 2)
    sym = "dG" if study["target"] == "G" else "dE"
    width = max(len(r["id"]) for r in study["records"])
    for rec in study["records"]:
        r = res["records"][rec["id"]]
        rel = r.get("relative_energy_kj_mol")
        if rel is not None:
            value = f"{sym} = {rel:.{decimals}f} kJ/mol"
        else:
            value = ", ".join(r["reason_fields"]) or ("settings listed" if study["purpose"] == "protocol_review" else "")
        mark = " (reference)" if rec["id"] == res.get("reference") else ""
        print(f"  {rec['id']:<{width}}  {DECISION_LABEL[r['decision']]:<21}  {value}{mark}")
    if res.get("reference_error"):
        print(f"  no relative energies: {res['reference_error'].replace('_', ' ')}")


def _audit(args: argparse.Namespace) -> int:
    try:
        study = load_study(args.study)
    except FileNotFoundError:
        return _error(f"study file not found: {args.study}")
    except StudyError as exc:
        print(f"calcreview: error: {args.study.name} is not a valid study:", file=sys.stderr)
        for problem in exc.problems:
            print(f"  {problem}", file=sys.stderr)
        return 2
    if not args.outputs.is_dir():
        return _error(f"outputs folder not found: {args.outputs}")
    files = [args.outputs / rec["file"] for rec in study["records"]]
    missing = [rec["file"] for rec, f in zip(study["records"], files) if not f.is_file()]
    if missing:
        return _error(f"not found in {args.outputs.name}: {', '.join(missing)}")
    rev = review(files, study)
    try:
        write_outputs(rev, args.out, study_path=args.study, outputs_dir=args.outputs, overwrite=args.overwrite)
    except FileExistsError as exc:
        return _error(str(exc))
    print(f"{study['series']}: {study['purpose']}, target {study['target']}")
    _print_summary(rev)
    for rid, message in rev.read_errors.items():
        print(f"  {rid}: could not be read ({message})")
    print(f"Report: {args.out / 'report.html'}")
    return exit_status(rev)


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.command == "audit":
        return _audit(args)
    return 2  # pragma: no cover - argparse requires a command


if __name__ == "__main__":
    raise SystemExit(main())
