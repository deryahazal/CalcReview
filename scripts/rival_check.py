"""Re-run the 2026-11-26 rival comparison (GoodVibes --check and cclib parsing).

Usage:
    python scripts/fetch_samples.py
    python scripts/rival_check.py
    python scripts/rival_check.py --cclib-python path/to/other/python.exe --json rival.json

GoodVibes runs in the current interpreter (pinned to 4.4.0 in the dev extra).
Each --cclib-python interpreter is asked to parse every real reference file, so
several cclib versions can be compared side by side (default: current interpreter).

A scenario is "caught" when the tool's own output flags the difference, and
"missed" when it reports the files as consistent or says nothing. The script
prints a Markdown table; it never edits the reference files.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXTERNAL = ROOT / "data" / "external"
KJ = 2625.499639
ANSI = re.compile(r"\x1b\[[0-9;]*m")

REAL_OUTPUTS = [
    "water_hf_solvent_cpcm.log",
    "water_hf_solvent_cpcm_cosmo.log",
    "water_hf_solvent_smd.log",
    "dvb_ir.out",
    "dvb_raman.out",
]


def run_goodvibes(files: list[str], *flags: str) -> str:
    with tempfile.TemporaryDirectory(prefix="cr_gv_") as tmp:
        for name in files:
            shutil.copy(EXTERNAL / name, Path(tmp) / name)
        env = dict(os.environ, NO_COLOR="1", PYTHONIOENCODING="utf-8")
        proc = subprocess.run(
            [sys.executable, "-m", "goodvibes", *files, *flags],
            cwd=tmp, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env,
        )
        return ANSI.sub("", proc.stdout + proc.stderr)


def gv_rows(out: str) -> dict[str, list[str]]:
    """Table rows keyed by structure name; values are the numeric columns
    E, ZPE, H, T.S, T.qh-S, G(T), qh-G(T)[, extra columns such as Boltz]."""
    rows = {}
    for line in out.splitlines():
        m = re.match(r"^o\s+(\S+)\s+(-?\d+\.\d+)\s", line)
        if m:
            rows[m.group(1)] = line.split()[2:]
    return rows


def same_solvation_for_all(out: str) -> bool:
    return bool(re.search(r"Using (CPCM|SMD|COSMO)\S* in all calculations", out))


def solvation_groups(out: str) -> list[set[str]]:
    groups = []
    for line in out.splitlines():
        m = re.match(r"^\s*\S\s+[^:]+:\s+(.+\.(?:log|out)(?:,\s*\S+\.(?:log|out))*)\s*$", line)
        if m and ("CPCM" in line or "SMD" in line or "COSMO" in line):
            groups.append({f.strip() for f in m.group(1).split(",")})
    return groups


def orca_gibbs(name: str) -> float:
    for line in (EXTERNAL / name).read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith("Final Gibbs free energy"):
            return float(line.split()[-2])
    raise ValueError(f"no Gibbs energy in {name}")


def protocol_cautions(out: str) -> list[str]:
    """Caution lines in the --check block other than the duplicate-structure warning."""
    lines = out.splitlines()
    try:
        start = next(i for i, l in enumerate(lines) if "Checks for thermochemistry" in l)
    except StopIteration:
        return []
    generic = ("duplicate", "standard concentration")  # advice that is not about a protocol difference
    return [l.strip() for l in lines[start:]
            if l.strip().startswith("x") and not any(g in l.lower() for g in generic)]


def goodvibes_scenarios() -> list[dict]:
    results = []

    out = run_goodvibes(["water_hf_solvent_cpcm.log", "water_hf_solvent_smd.log"], "--check")
    groups = solvation_groups(out)
    separated = any("water_hf_solvent_smd.log" in g and "water_hf_solvent_cpcm.log" not in g for g in groups)
    results.append({"id": "solvent_cpcm_vs_smd", "data": "real", "difference_kj_mol": 0.016,
                    "status": "caught" if separated else "missed",
                    "evidence": "separate solvation groups" if separated else "grouped together"})

    out = run_goodvibes(["water_hf_solvent_cpcm.log", "water_hf_solvent_cpcm_cosmo.log"], "--check")
    groups = solvation_groups(out)
    together = same_solvation_for_all(out) or any(
        {"water_hf_solvent_cpcm.log", "water_hf_solvent_cpcm_cosmo.log"} <= g for g in groups)
    cautions = protocol_cautions(out)
    status = "missed" if together or not cautions else "caught"
    results.append({"id": "solvent_cpcm_vs_cosmo", "data": "real", "difference_kj_mol": 1.56,
                    "status": status,
                    "evidence": "reported as one solvation model for both files" if together
                                else "; ".join(cautions) or "no caution"})

    out = run_goodvibes(["dvb_ir.out", "dvb_raman.out"], "--check")
    cautions = protocol_cautions(out)
    dg = (orca_gibbs("dvb_ir.out") - orca_gibbs("dvb_raman.out")) * KJ
    results.append({"id": "hessian_analytic_vs_numerical", "data": "real", "difference_kj_mol": round(dg, 2),
                    "status": "caught" if cautions else "missed",
                    "evidence": "; ".join(cautions) or "only duplicate-structure warning"})

    out = run_goodvibes(["dvb_ir.out"])
    row = gv_rows(out).get("dvb_ir")
    g_orca = orca_gibbs("dvb_ir.out")
    if row:
        g_rrho, g_qh = float(row[5]), float(row[6])
        results.append({"id": "gibbs_column_rrho_vs_orca", "data": "real",
                        "difference_kj_mol": round((g_rrho - g_orca) * KJ, 2),
                        "status": "missed" if abs(g_rrho - g_orca) * KJ > 0.1 else "n/a",
                        "evidence": f"G(T)={g_rrho} qh-G(T)={g_qh} ORCA G={g_orca} "
                                    f"(qh-G vs ORCA {abs(g_qh - g_orca) * KJ:.3f} kJ/mol); no note in output"})
    else:
        results.append({"id": "gibbs_column_rrho_vs_orca", "data": "real", "status": "error", "evidence": "row not found"})

    out = run_goodvibes(["dvb_ir.out", "SYN_truncated.out"], "--check")
    caught = "SYN_truncated.out may not have terminated normally" in out
    results.append({"id": "truncated_job", "data": "synthetic", "difference_kj_mol": None,
                    "status": "caught" if caught else "missed",
                    "evidence": "omitted with warning" if caught else "no warning"})

    out = run_goodvibes(["dvb_ir.out", "SYN_imag.out"], "--check", "--boltz")
    row = gv_rows(out).get("SYN_imag")
    weight = row[-1] if row else None
    # Any line other than the command echo and the table row that talks about imaginary modes counts as a warning.
    warned = any(
        re.search(r"imaginary|imag\. freq|negative freq", l, re.IGNORECASE)
        for l in out.splitlines()
        if "Requested:" not in l and not l.startswith("o ")
    )
    results.append({"id": "imaginary_mode_without_flag", "data": "synthetic", "difference_kj_mol": None,
                    "status": "caught" if warned or row is None else "missed",
                    "evidence": f"Boltzmann weight {weight} with no imaginary-mode warning" if row and not warned
                                else "flagged or excluded"})
    return results


CCLIB_PROBE = r"""
import json, sys, os, logging, traceback
logging.disable(logging.CRITICAL)
import cclib
res = {"cclib": cclib.__version__, "files": {}}
for path in sys.argv[1:]:
    name = os.path.basename(path)
    try:
        d = cclib.io.ccread(path)
        if d is not None and hasattr(d, "parsed_data"):   # 2.x returns a collection
            items = d.parsed_data if isinstance(d.parsed_data, list) else [d.parsed_data]
            d = items[0] if items else None
        sc = getattr(d, "scfenergies", None)
        res["files"][name] = {"status": "ok" if sc is not None else "empty",
                              "scfenergies_last": None if sc is None else float(sc[-1]),
                              "freeenergy": getattr(d, "freeenergy", None)}
    except Exception as e:
        tb = traceback.extract_tb(e.__traceback__)[-1]
        res["files"][name] = {"status": "crash", "error": f"{type(e).__name__} at {os.path.basename(tb.filename)}:{tb.lineno}"}
print(json.dumps(res))
"""


def cclib_check(python: str) -> dict:
    exe = Path(python).resolve()
    if not exe.exists():
        return {"cclib": f"interpreter not found: {python}"}
    proc = subprocess.run([str(exe), "-I", "-c", CCLIB_PROBE, *[str(EXTERNAL / f) for f in REAL_OUTPUTS]],
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    try:
        return json.loads(proc.stdout.strip().splitlines()[-1])
    except (IndexError, json.JSONDecodeError):
        return {"cclib": "unavailable", "error": proc.stderr.strip()[-300:]}


def goodvibes_version() -> str:
    try:
        from importlib.metadata import version
        return version("goodvibes")
    except Exception:  # noqa: BLE001
        return "not installed"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--cclib-python", action="append", default=[], help="interpreter with a cclib version to test")
    ap.add_argument("--json", type=Path, help="also write machine-readable results here")
    args = ap.parse_args()

    missing = [f for f in REAL_OUTPUTS + ["SYN_truncated.out", "SYN_imag.out"] if not (EXTERNAL / f).exists()]
    if missing:
        print(f"missing reference files {missing}; run: python scripts/fetch_samples.py", file=sys.stderr)
        return 1

    gv = goodvibes_scenarios()
    cc = [cclib_check(p) for p in (args.cclib_python or [sys.executable])]

    print(f"## GoodVibes {goodvibes_version()} `--check`\n")
    print("| Scenario | Data | Difference (kJ/mol) | Result | Evidence |")
    print("|---|---|---:|---|---|")
    for r in gv:
        diff = "" if r.get("difference_kj_mol") is None else f"{r['difference_kj_mol']:.2f}"
        print(f"| {r['id']} | {r['data']} | {diff} | {r['status']} | {r['evidence']} |")

    print("\n## cclib parsing of the real reference files\n")
    print("| cclib | " + " | ".join(REAL_OUTPUTS) + " |")
    print("|---|" + "---|" * len(REAL_OUTPUTS))
    for c in cc:
        files = c.get("files", {})
        cells = [files.get(f, {}).get("status", "-") for f in REAL_OUTPUTS]
        print(f"| {c.get('cclib')} | " + " | ".join(cells) + " |")

    if args.json:
        args.json.write_text(json.dumps({"goodvibes": goodvibes_version(), "scenarios": gv, "cclib": cc}, indent=2),
                             encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
