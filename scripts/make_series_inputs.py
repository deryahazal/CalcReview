"""Generate ORCA 6.1 inputs for the 1,2-ethanediol conformer series.

Usage:
    python -m pip install -e ".[series]"
    python scripts/make_series_inputs.py

Writes data/series/ethanediol/inputs/*.inp and starting geometries.
Conformers come from RDKit ETKDG + MMFF with a fixed seed, so the output is
reproducible. Four distinct low-energy conformers become A-D. Each gets the
reference protocol; six records get one deliberate protocol deviation each.
ORCA itself is run separately (see data/series/ethanediol/README.md).
"""

from __future__ import annotations

from pathlib import Path

from rdkit import Chem
from rdkit.Chem import AllChem, rdMolAlign

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "series" / "ethanediol" / "inputs"
SEED = 20261126
N_EMBED = 60
N_KEEP = 4
RMSD_DUP = 0.3  # Angstrom, heavy atoms + OH hydrogens (all atoms used here)

REFERENCE = "B3LYP D3BJ def2-SVP TightSCF Opt Freq CPCM(water)"

# id -> (conformer, keyword line, extra blocks, intended deviation)
RECORDS = {
    "A": ("A", REFERENCE, "", "reference protocol"),
    "B": ("B", REFERENCE, "", "reference protocol"),
    "C": ("C", REFERENCE, "", "reference protocol"),
    "D": ("D", REFERENCE, "", "reference protocol"),
    "B_numfreq": ("B", REFERENCE.replace(" Freq ", " NumFreq "), "", "numerical instead of analytic Hessian"),
    "C_methanol": ("C", REFERENCE.replace("CPCM(water)", "CPCM(methanol)"), "", "different solvent"),
    "C_nocosx": ("C", REFERENCE + " NoCOSX", "", "COSX switched off"),
    "D_defgrid1": ("D", REFERENCE + " DefGrid1", "", "coarser integration grid"),
    "D_sp": ("D", "B3LYP D3BJ def2-SVP TightSCF CPCM(water)", "", "single point on the MMFF geometry: no optimisation, no frequencies"),
    "A_maxiter2": ("A", REFERENCE, "%geom\n  MaxIter 2\nend\n", "optimisation stopped after 2 cycles (not converged)"),
}

COMMON_BLOCKS = "%pal\n  nprocs 4\nend\n%maxcore 1000\n%output\n  JSONPropFile true\nend\n"


def conformers() -> tuple[Chem.Mol, list[int]]:
    mol = Chem.AddHs(Chem.MolFromSmiles("OCCO"))
    params = AllChem.ETKDGv3()
    params.randomSeed = SEED
    cids = list(AllChem.EmbedMultipleConfs(mol, numConfs=N_EMBED, params=params))
    results = AllChem.MMFFOptimizeMoleculeConfs(mol, maxIters=2000)
    energies = {cid: e for cid, (conv, e) in zip(cids, results)}

    # Mirror image of every conformer: gauche(+) and gauche(-) forms of the same
    # conformer have identical energies and must count as duplicates.
    mirror = Chem.Mol(mol)
    for conf in mirror.GetConformers():
        for i in range(mirror.GetNumAtoms()):
            p = conf.GetAtomPosition(i)
            conf.SetAtomPosition(i, (-p.x, p.y, p.z))

    def distinct(cid: int, k: int) -> bool:
        return (rdMolAlign.GetBestRMS(mol, mol, k, cid) > RMSD_DUP
                and rdMolAlign.GetBestRMS(mirror, mol, k, cid) > RMSD_DUP)

    kept: list[int] = []
    for cid in sorted(cids, key=energies.get):
        if all(distinct(cid, k) for k in kept):
            kept.append(cid)
        if len(kept) == N_KEEP:
            break
    if len(kept) < N_KEEP:
        raise SystemExit(f"only {len(kept)} distinct conformers found")
    return mol, kept


def xyz_block(mol: Chem.Mol, cid: int) -> str:
    conf = mol.GetConformer(cid)
    rows = []
    for atom in mol.GetAtoms():
        p = conf.GetAtomPosition(atom.GetIdx())
        rows.append(f"  {atom.GetSymbol():<2} {p.x:14.8f} {p.y:14.8f} {p.z:14.8f}")
    return "\n".join(rows)


def oco_dihedral(mol: Chem.Mol, cid: int) -> float:
    from rdkit.Chem import rdMolTransforms
    heavy = [a.GetIdx() for a in mol.GetAtoms() if a.GetSymbol() != "H"]  # O C C O
    return rdMolTransforms.GetDihedralDeg(mol.GetConformer(cid), *heavy)


def main() -> int:
    mol, kept = conformers()
    OUT.mkdir(parents=True, exist_ok=True)
    labels = dict(zip("ABCD", kept))
    summary = ["| Conformer | RDKit conf id | O-C-C-O dihedral (deg) | MMFF rel. energy (kcal/mol) |",
               "|---|---:|---:|---:|"]
    props = AllChem.MMFFGetMoleculeProperties(mol)
    e = {cid: AllChem.MMFFGetMoleculeForceField(mol, props, confId=cid).CalcEnergy() for cid in kept}
    e0 = min(e.values())
    for label, cid in labels.items():
        summary.append(f"| {label} | {cid} | {oco_dihedral(mol, cid):.1f} | {e[cid] - e0:.2f} |")
    for rec_id, (conf_label, keywords, extra, deviation) in RECORDS.items():
        text = (
            f"# CalcReview ethanediol series - record {rec_id} (conformer {conf_label})\n"
            f"# Deviation from reference: {deviation}\n"
            f"! {keywords}\n{COMMON_BLOCKS}{extra}"
            f"* xyz 0 1\n{xyz_block(mol, labels[conf_label])}\n*\n"
        )
        (OUT / f"{rec_id}.inp").write_text(text, encoding="utf-8", newline="\n")
    (OUT.parent / "conformers.md").write_text(
        "# Starting conformers (RDKit ETKDGv3 + MMFF, seed %d)\n\n%s\n" % (SEED, "\n".join(summary)),
        encoding="utf-8", newline="\n")
    print("\n".join(summary))
    print(f"wrote {len(RECORDS)} inputs to {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
