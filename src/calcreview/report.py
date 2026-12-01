"""Output folder of one audit: report.html, energies.csv, findings.json, run.json, study.yml.

Numbers are stored at full precision in the CSV and JSON files and rounded
only for display in the HTML report. No absolute path is written anywhere:
files are named as in the study, folders by their last component.
"""

from __future__ import annotations

import csv
import io
import json
import platform
from datetime import datetime, timezone
from html import escape
from importlib import metadata
from pathlib import Path
from typing import Any

from . import Review, __version__
from .rules import ELIGIBLE, INSUFFICIENT, MISMATCH, NOT_APPLICABLE, TARGET_ENERGY_FIELD, check_requirements

OUTPUT_FILES = ("report.html", "energies.csv", "findings.json", "run.json", "study.yml")
RULES_URL = "https://github.com/deryahazal/CalcReview/blob/main/docs/decision_rules.md"

DECISION_LABEL = {
    ELIGIBLE: "eligible",
    MISMATCH: "mismatch",
    INSUFFICIENT: "insufficient evidence",
    NOT_APPLICABLE: "not applicable",
}
STATUS_LABEL = {MISMATCH: "mismatch", INSUFFICIENT: "insufficient evidence"}
TARGET_LABEL = {"E": "final electronic energy E", "G": "Gibbs free energy G"}
PURPOSE_LABEL = {
    "conformer_ranking": "conformer ranking (same protocol, solvent included)",
    "solvent_effect": "solvent effect (solvation settings may differ)",
    "protocol_review": "protocol review (settings side by side, nothing ranked)",
}
REFERENCE_ERROR_LABEL = {
    "reference_not_eligible": "the declared reference is not eligible, so no relative energy is computed",
    "no_eligible_record": "no record is eligible, so no relative energy is computed",
}
REQUIREMENT_LABEL = {
    "termination.normal": "the job must terminate normally",
    "scf.converged": "the SCF must converge",
    "geometry.optimization": "the geometry must be shown to be a minimum (converged optimisation)",
    "stationary_point.n_imaginary": "the frequency calculation must show no imaginary mode",
    "energy.E_final": "the final electronic energy must be printed",
    "energy.G": "the Gibbs free energy must be printed",
}

FIELD_GROUPS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Job", ("program.version", "job.type", "termination.normal", "scf.converged",
             "scf.convergence_level", "geometry.optimization")),
    ("Electronic state", ("molecule.charge", "molecule.multiplicity")),
    ("Electronic protocol", ("method.hamiltonian", "method.functional", "basis.orbital", "dispersion",
                             "approx.ri", "basis.auxiliary", "grid.angular_max")),
    ("Solvation", ("solvation.model", "solvation.epsilon_function", "solvation.solvent",
                   "solvation.epsilon", "solvation.refrac")),
    ("Frequencies and thermochemistry", ("thermo.hessian_method", "stationary_point.n_imaginary",
                                         "stationary_point.lowest_mode_cm", "thermo.temperature_K",
                                         "thermo.pressure_atm", "thermo.entropy_model", "thermo.program")),
    ("Energies (Eh)", ("energy.E_final", "energy.G", "energy.G_minus_Eel", "energy.smd_cds")),
)


# helpers ---------------------------------------------------------------------------

def _present(fv: dict[str, Any] | None) -> bool:
    return fv is not None and fv.get("origin") != "not_found"


def _fmt_value(value: Any) -> str:
    if isinstance(value, bool):
        return "yes" if value else "no"
    if value is None:
        return ""
    return str(value)


def _evidence(fv: dict[str, Any] | None) -> dict[str, Any] | None:
    """The part of a field value that goes into findings.json."""
    if fv is None:
        return None
    keep = ("value", "origin", "line", "quote", "unit", "searched", "note")
    return {k: fv[k] for k in keep if k in fv}


def _records(rev: Review) -> list[dict[str, Any]]:
    return rev.study["records"]


def _target_energy(rev: Review, rid: str) -> float | None:
    fv = rev.fingerprints[rid].get(TARGET_ENERGY_FIELD.get(rev.study["target"], ""))
    return fv["value"] if _present(fv) else None


def exit_status(rev: Review) -> int:
    """0 when every record can be used as declared, 1 when something needs attention."""
    res = rev.result
    if rev.study["purpose"] == "protocol_review":
        return 1 if rev.read_errors or any(r["reason_fields"] for r in res["records"].values()) else 0
    if res.get("reference_error"):
        return 1
    return 0 if all(r["decision"] == ELIGIBLE for r in res["records"].values()) else 1


# machine-readable outputs -------------------------------------------------------------

def energies_csv(rev: Review) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["record", "conformer", "file", "decision", "reasons", "target",
                "energy_Eh", "relative_kJ_mol", "boltzmann_weight", "reference"])
    ref = rev.result.get("reference")
    for rec in _records(rev):
        rid = rec["id"]
        r = rev.result["records"][rid]
        energy = _target_energy(rev, rid)
        w.writerow([
            rid, rec.get("conformer", ""), rec["file"], r["decision"], ";".join(r["reason_fields"]),
            rev.study["target"], "" if energy is None else repr(energy),
            "" if r.get("relative_energy_kj_mol") is None else repr(r["relative_energy_kj_mol"]),
            "" if r.get("boltzmann_weight") is None else repr(r["boltzmann_weight"]),
            "yes" if rid == ref else "",
        ])
    return buf.getvalue()


def findings_json(rev: Review) -> dict[str, Any]:
    res = rev.result
    baseline = res.get("baseline")
    records = {}
    for rec in _records(rev):
        rid = rec["id"]
        r = res["records"][rid]
        fp = rev.fingerprints[rid]
        details = []
        for field, status in r.get("findings", {}).items():
            details.append({
                "field": field,
                "status": status,
                "record": _evidence(fp.get(field)),
                "baseline": None if baseline in (None, rid) else _evidence(rev.fingerprints[baseline].get(field)),
            })
        entry = {
            "file": rec["file"],
            "conformer": rec.get("conformer"),
            "decision": r["decision"],
            "reason_fields": r["reason_fields"],
            "findings": details,
            "relative_energy_kj_mol": r.get("relative_energy_kj_mol"),
            "boltzmann_weight": r.get("boltzmann_weight"),
            "evidence": r.get("evidence", []),
        }
        if "duplicate_of" in r:
            entry["duplicate_of"] = r["duplicate_of"]
        if rid in rev.read_errors:
            entry["read_error"] = rev.read_errors[rid]
        records[rid] = entry
    out: dict[str, Any] = {
        "calcreview_version": __version__,
        "series": rev.study["series"],
        "purpose": rev.study["purpose"],
        "target": rev.study["target"],
        "reference_declared": rev.study["reference"],
        "reference": res.get("reference"),
        "baseline": baseline,
        "records": records,
        "fingerprints": {rid: {k: _evidence(v) for k, v in fp.items()} for rid, fp in rev.fingerprints.items()},
    }
    for key in ("reference_error", "reference_tie"):
        if key in res:
            out[key] = res[key]
    return out


def _package_version(name: str) -> str | None:
    try:
        return metadata.version(name)
    except metadata.PackageNotFoundError:
        return None


def run_json(rev: Review, *, outputs_name: str, study_name: str, study_sha256: str, created: str) -> dict[str, Any]:
    return {
        "calcreview_version": __version__,
        "created_utc": created,
        "python": platform.python_version(),
        "packages": {name: _package_version(name) for name in ("pyyaml", "jsonschema")},
        "outputs_folder": outputs_name,
        "study": {"file": study_name, "sha256": study_sha256},
        "inputs": [
            {"record": rec["id"], "file": rec["file"], "sha256": rev.sha256[rec["id"]], "bytes": rev.sizes[rec["id"]]}
            for rec in _records(rev)
        ],
        "temperature_K": (rev.study.get("thermo") or {}).get("temperature_K", 298.15),
        "decimals": rev.study.get("decimals", 2),
    }


# HTML ----------------------------------------------------------------------------------

CSS = """
body { font-family: Georgia, "Times New Roman", serif; color: #000; background: #fff;
       max-width: 1100px; margin: 2rem auto; padding: 0 1.5rem; line-height: 1.45; font-size: 16px; }
h1 { font-size: 1.6rem; margin-bottom: 0.2rem; }
h2 { font-size: 1.25rem; margin-top: 2.2rem; border-bottom: 1px solid #000; padding-bottom: 0.2rem; }
h3 { font-size: 1.05rem; margin-top: 1.4rem; }
table { border-collapse: collapse; margin: 0.8rem 0; }
th, td { text-align: left; vertical-align: top; padding: 0.3rem 0.7rem 0.3rem 0; }
thead th { border-top: 2px solid #000; border-bottom: 1px solid #000; }
tbody tr:last-child td { border-bottom: 2px solid #000; }
td.num, th.num { text-align: right; }
code, .quote { font-family: Consolas, "Courier New", monospace; font-size: 0.95em; }
.quote { white-space: pre-wrap; word-break: break-all; }
.differs { font-weight: bold; }
.missing { font-style: italic; }
details summary { cursor: pointer; }
dl.summary { display: grid; grid-template-columns: max-content auto; gap: 0.2rem 1.2rem; }
dl.summary dt { font-weight: bold; }
dl.summary dd { margin: 0; }
.filter label { margin-right: 1.2rem; }
.wide { overflow-x: auto; }
@media print { .filter { display: none; } details { display: block; } }
"""

SCRIPT = """
document.querySelectorAll('.filter input').forEach(function (box) {
  box.addEventListener('change', function () {
    var shown = {};
    document.querySelectorAll('.filter input').forEach(function (b) { shown[b.value] = b.checked; });
    document.querySelectorAll('tr[data-decision]').forEach(function (row) {
      row.style.display = shown[row.getAttribute('data-decision')] ? '' : 'none';
    });
  });
});
"""


def _e(value: Any) -> str:
    return escape(_fmt_value(value), quote=True)


def _cell_evidence(fv: dict[str, Any] | None) -> str:
    """Value with its source line, or 'not found' with what was searched."""
    if fv is None:
        return '<span class="missing">not read</span>'
    if not _present(fv):
        text = "not found"
        if fv.get("value") is not None:
            text += f" (inferred: {_fmt_value(fv['value'])})"
        searched = f"searched {fv['searched']}" if fv.get("searched") else ""
        note = "; ".join(x for x in (fv.get("note", ""), searched) if x)
        if note:
            return (f'<details><summary class="missing">{escape(text)}</summary>'
                    f"{escape(note)}</details>")
        return f'<span class="missing">{escape(text)}</span>'
    origin = {"output_line": "output", "input_echo": "input echo", "version_default": "version default"}.get(
        fv.get("origin", ""), fv.get("origin", ""))
    line = f"line {fv['line']}, {origin}" if "line" in fv else origin
    quote = f'<div class="quote">{escape(fv["quote"])}</div>' if fv.get("quote") else ""
    return f"<details><summary>{_e(fv['value'])}</summary>{escape(line)}{quote}</details>"


def _summary_section(rev: Review, created: str) -> str:
    study, res = rev.study, rev.result
    counts: dict[str, int] = {}
    for r in res["records"].values():
        counts[r["decision"]] = counts.get(r["decision"], 0) + 1
    count_text = ", ".join(f"{n} {DECISION_LABEL[d]}" for d, n in counts.items())
    if study["purpose"] == "protocol_review":
        ref_text = "none (protocol review)"
    elif res.get("reference_error"):
        ref_text = f"none: {REFERENCE_ERROR_LABEL[res['reference_error']]}"
    else:
        ref_text = escape(res["reference"])
        if study["reference"] == "lowest_eligible":
            ref_text += " (lowest eligible record)"
        if res.get("reference_tie"):
            ref_text += "; several records tie for the lowest energy, the first in the study was taken"
    temperature = (study.get("thermo") or {}).get("temperature_K", 298.15)
    rows = [
        ("Series", escape(study["series"])),
        ("Purpose", escape(PURPOSE_LABEL[study["purpose"]])),
        ("Compared energy", escape(TARGET_LABEL[study["target"]])),
        ("Reference", ref_text),
        ("Protocol compared with", escape(res.get("baseline") or "none")),
        ("Boltzmann temperature", f"{temperature:g} K"),
        ("Records", escape(f"{len(res['records'])}: {count_text}")),
        ("Created", escape(f"{created} with CalcReview {__version__}")),
    ]
    items = "".join(f"<dt>{k}</dt><dd>{v}</dd>" for k, v in rows)
    return f'<dl class="summary">{items}</dl>'


def _energy_section(rev: Review) -> str:
    study, res = rev.study, rev.result
    decimals = study.get("decimals", 2)
    sym = "ΔG" if study["target"] == "G" else "ΔE"
    present = [d for d in DECISION_LABEL if any(r["decision"] == d for r in res["records"].values())]
    boxes = "".join(f'<label><input type="checkbox" value="{d}" checked> {DECISION_LABEL[d]}</label>'
                    for d in present)
    rows = []
    for rec in _records(rev):
        rid = rec["id"]
        r = res["records"][rid]
        rel = r.get("relative_energy_kj_mol")
        w = r.get("boltzmann_weight")
        name = escape(rid) + (" (reference)" if rid == res.get("reference") else "")
        reasons = ", ".join(f"<code>{escape(f)}</code>" for f in r["reason_fields"])
        rows.append(
            f'<tr data-decision="{r["decision"]}"><td>{name}</td><td>{_e(rec.get("conformer", ""))}</td>'
            f'<td><code>{_e(rec["file"])}</code></td><td>{DECISION_LABEL[r["decision"]]}</td>'
            f'<td class="num">{"" if rel is None else f"{rel:.{decimals}f}"}</td>'
            f'<td class="num">{"" if w is None else f"{100 * w:.1f}"}</td><td>{reasons}</td></tr>')
    note = ("<p>Relative energies and weights are given only for eligible records. An empty cell "
            "means the record is not ranked; the reasons are listed in the next section.</p>")
    return (f'<div class="filter">Show: {boxes}</div><div class="wide"><table><thead><tr>'
            f'<th>Record</th><th>Conformer</th><th>File</th><th>Decision</th>'
            f'<th class="num">{sym} (kJ/mol)</th><th class="num">Weight (%)</th><th>Reasons</th>'
            f'</tr></thead><tbody>{"".join(rows)}</tbody></table></div>{note}')


def _excluded_section(rev: Review) -> str:
    study, res = rev.study, rev.result
    baseline = res.get("baseline")
    blocks = []
    for rec in _records(rev):
        rid = rec["id"]
        r = res["records"][rid]
        if r["decision"] == ELIGIBLE or (study["purpose"] == "protocol_review" and not r["reason_fields"]
                                          and rid not in rev.read_errors):
            continue
        head = f"<h3>{escape(rid)}: {DECISION_LABEL[r['decision']]}</h3>"
        parts = []
        if rid in rev.read_errors:
            parts.append(f"<p>The file could not be read: <code>{escape(rev.read_errors[rid])}</code></p>")
        if "duplicate_of" in r:
            parts.append(f"<p>The file content is identical to record <b>{escape(r['duplicate_of'])}</b> "
                         "(same SHA-256). It is not counted a second time.</p>")
        findings = r.get("findings", {})
        if findings:
            requirements = check_requirements(rev.fingerprints[rid], study["target"],
                                              study.get("minimum_required", True))
            compared_head = f"Compared protocol ({escape(baseline)})" if baseline else "Compared with"
            rows = []
            for field, status in findings.items():
                fv = rev.fingerprints[rid].get(field)
                if field in requirements:
                    other = f"requirement: {escape(REQUIREMENT_LABEL.get(field, field))}"
                else:
                    other = _cell_evidence(rev.fingerprints[baseline].get(field)) if baseline else ""
                rows.append(f"<tr><td><code>{escape(field)}</code></td><td>{STATUS_LABEL[status]}</td>"
                            f"<td>{_cell_evidence(fv)}</td><td>{other}</td></tr>")
            parts.append(f'<div class="wide"><table><thead><tr><th>Field</th><th>Finding</th>'
                         f'<th>This record ({escape(rid)})</th><th>{compared_head}</th></tr></thead>'
                         f'<tbody>{"".join(rows)}</tbody></table></div>')
        if not parts:
            continue
        blocks.append(head + "".join(parts))
    if not blocks:
        return "<p>Every record is eligible.</p>"
    intro = ("<p>A <b>mismatch</b> means the output shows a setting or result that differs from the "
             "reference protocol or fails a requirement. <b>Insufficient evidence</b> means the output "
             "does not print what is needed to decide. Open a value to see its source line.</p>")
    return intro + "".join(blocks)


def _fingerprint_section(rev: Review) -> str:
    study, res = rev.study, rev.result
    ids = [rec["id"] for rec in _records(rev)]
    baseline = res.get("baseline")
    declared = study.get("expected_protocol") or {}
    known = {f for _, fields in FIELD_GROUPS for f in fields}
    extra = sorted({k for fp in rev.fingerprints.values() for k in fp} - known)
    groups = list(FIELD_GROUPS) + ([("Other", tuple(extra))] if extra else [])
    head = "".join(f"<th>{escape(rid)}</th>" for rid in ids)
    decl_head = "<th>Declared</th>" if declared else ""
    body = []
    for title, fields in groups:
        body.append(f'<tr><th colspan="{len(ids) + 1 + bool(declared)}">{escape(title)}</th></tr>')
        for field in fields:
            if not any(field in rev.fingerprints[rid] for rid in ids):
                continue
            cells = []
            for rid in ids:
                fv = rev.fingerprints[rid].get(field)
                differs = (baseline is not None and rid != baseline
                           and field in res["records"][rid].get("findings", {}))
                cls = ' class="differs"' if differs else ""
                cells.append(f"<td{cls}>{_cell_evidence(fv)}</td>")
            decl = f"<td>{_e(declared.get(field, ''))}</td>" if declared else ""
            body.append(f"<tr><td><code>{escape(field)}</code></td>{decl}{''.join(cells)}</tr>")
    note = ("<p>Bold cells are the fields that make a record differ from the protocol it is compared "
            f"with{f' ({escape(baseline)})' if baseline else ''} or fail a requirement. ")
    if declared:
        note += "The declared column repeats the study's expected protocol; it never changes a decision. "
    note += "Open a value to see the line it was read from.</p>"
    return (f'{note}<div class="wide"><table><thead><tr><th>Field</th>{decl_head}{head}</tr></thead>'
            f'<tbody>{"".join(body)}</tbody></table></div>')


def _inputs_section(rev: Review) -> str:
    rows = "".join(
        f"<tr><td>{escape(rec['id'])}</td><td><code>{escape(rec['file'])}</code></td>"
        f"<td class=\"num\">{rev.sizes[rec['id']]:,}</td><td><code>{rev.sha256[rec['id']]}</code></td></tr>"
        for rec in _records(rev))
    return ("<div class=\"wide\"><table><thead><tr><th>Record</th><th>File</th><th class=\"num\">Bytes</th>"
            f"<th>SHA-256</th></tr></thead><tbody>{rows}</tbody></table></div>")


def _method_section(rev: Review) -> str:
    sym = "G" if rev.study["target"] == "G" else "E"
    return f"""
<p>Every setting is read from one line of the ORCA output and kept as evidence. The input echo is
used only when the output itself prints nothing for that setting. A value the output does not print
is reported as not found and is never guessed.</p>
<p>Each record must meet the requirements for the compared energy (normal termination, SCF
convergence, a printed energy and, unless the study sets <code>minimum_required: false</code>,
evidence of a minimum). It must also agree with the compared protocol on every field that the purpose
fixes. A record with any mismatch is excluded as a mismatch; otherwise a record with missing
information is excluded as insufficient evidence. Identical files are counted once.</p>
<p>Relative energies use unrounded values: &Delta;{sym} = ({sym}<sub>i</sub> &minus; {sym}<sub>ref</sub>)
&times; 2625.499639 kJ/mol per hartree (CODATA 2018). Boltzmann weights are computed over eligible
records only. Values are rounded for display only; <code>energies.csv</code> keeps full precision.
Full rules: <a href="{RULES_URL}">docs/decision_rules.md</a>.</p>
<p>Limitations: ORCA text outputs only, verified on ORCA 6.0.1 and 6.1.1. The conformer identity is
taken from the study file; geometries are not compared. A frequency job on a geometry that is not a
stationary point can show no imaginary mode; linking a record to the optimisation that produced its
geometry is not implemented yet.</p>
"""


def report_html(rev: Review, created: str) -> str:
    title = f"CalcReview report: {rev.study['series']}"
    sections = [("Summary", _summary_section(rev, created))]
    if rev.study["purpose"] != "protocol_review":
        sections.append(("Relative energies", _energy_section(rev)))
        sections.append(("Excluded records", _excluded_section(rev)))
    elif any(r["reason_fields"] for r in rev.result["records"].values()) or rev.read_errors:
        sections.append(("Records with problems", _excluded_section(rev)))
    sections += [
        ("Protocol fingerprints", _fingerprint_section(rev)),
        ("Input files", _inputs_section(rev)),
        ("Method and limitations", _method_section(rev)),
    ]
    body = "".join(f"<h2>{escape(h)}</h2>{s}" for h, s in sections)
    return (f'<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width, initial-scale=1">'
            f"<title>{escape(title)}</title><style>{CSS}</style></head>"
            f"<body><h1>{escape(title)}</h1>{body}<script>{SCRIPT}</script></body></html>\n")


# writing -----------------------------------------------------------------------------------

def existing_outputs(out_dir: Path) -> list[str]:
    return [name for name in OUTPUT_FILES if (out_dir / name).exists()]


def write_outputs(rev: Review, out_dir: Path, *, study_path: Path, outputs_dir: Path,
                  overwrite: bool = False) -> list[Path]:
    """Write the five output files. Refuses to replace existing ones unless ``overwrite``."""
    import hashlib

    out_dir = Path(out_dir)
    clash = existing_outputs(out_dir)
    if clash and not overwrite:
        raise FileExistsError(f"{out_dir.name}: would replace {', '.join(clash)}; use --overwrite")
    out_dir.mkdir(parents=True, exist_ok=True)
    created = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    study_bytes = Path(study_path).read_bytes()
    contents: dict[str, bytes] = {
        "report.html": report_html(rev, created).encode("utf-8"),
        "energies.csv": energies_csv(rev).encode("utf-8"),
        "findings.json": (json.dumps(findings_json(rev), indent=2, ensure_ascii=False) + "\n").encode("utf-8"),
        "run.json": (json.dumps(run_json(rev, outputs_name=Path(outputs_dir).resolve().name,
                                         study_name=Path(study_path).name,
                                         study_sha256=hashlib.sha256(study_bytes).hexdigest(),
                                         created=created), indent=2) + "\n").encode("utf-8"),
        "study.yml": study_bytes,
    }
    written = []
    for name in OUTPUT_FILES:
        target = out_dir / name
        tmp = target.with_name(target.name + ".tmp")
        tmp.write_bytes(contents[name])
        tmp.replace(target)
        written.append(target)
    return written
