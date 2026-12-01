# 1,2-Ethanediol conformer series

The project's own demo data set: four conformers of 1,2-ethanediol computed with
one reference protocol, plus six records that each differ from it in one
deliberate way. All outputs are real ORCA 6.1.1 calculations, not edited text;
they are not distributed with the repository (see below).

| Record | Conformer | Deviation from the reference protocol |
|---|---|---|
| A, B, C, D | A–D | none: `B3LYP D3BJ def2-SVP TightSCF Opt Freq CPCM(water)` |
| B_numfreq | B | `NumFreq` instead of `Freq` |
| C_methanol | C | `CPCM(methanol)` instead of `CPCM(water)` |
| C_nocosx | C | `NoCOSX` |
| D_defgrid1 | D | `DefGrid1` (coarser grid) |
| D_sp | D | single point on the MMFF start geometry |
| A_maxiter2 | A | `%geom MaxIter 2 end` (optimisation cannot converge) |

Starting geometries: RDKit ETKDGv3 + MMFF with a fixed seed, mirror images
removed (see `conformers.md`). Regenerate with:

```powershell
python -m pip install -e ".[series]"
python scripts/make_series_inputs.py
```

## Running the series (ORCA 6.1.1)

ORCA is free for academic use after registration at the ORCA forum. Parallel
runs need the full path to the `orca` executable and MS-MPI on Windows.

Redirect the output through `cmd /c`, not PowerShell's `>`: Windows
PowerShell 5.1 writes redirected text as UTF-16, which the reader does not
decode. `cmd` keeps the bytes ORCA writes.

Start with one job to check the timing and that `A.property.json` appears.
From this folder:

```powershell
New-Item -ItemType Directory -Force runs | Out-Null; Copy-Item inputs\A.inp runs\; Set-Location runs; cmd /c "C:\ORCA_6.1.1\orca.exe A.inp > A.out"
```

Then the other nine, still inside `runs`:

```powershell
Get-ChildItem ..\inputs\*.inp | Where-Object { $_.BaseName -ne "A" } | ForEach-Object { Copy-Item $_.FullName .; cmd /c "C:\ORCA_6.1.1\orca.exe $($_.Name) > $($_.BaseName).out" }
```

Adjust the ORCA path and `nprocs` in the inputs to your machine. Expected cost:
a few minutes per job on a laptop; `B_numfreq` is the slowest.

`runs/` is git-ignored. `tests/test_series.py` runs the cases in
`answer_key.json` whenever `outputs/A.out` or `runs/A.out` exists. Copy the
`*.out` and `*.property.json` files into `outputs/` only once the licence
question below is settled.

## First run (ORCA 6.1.1, 28 November 2026)

All ten jobs ended with `ORCA TERMINATED NORMALLY` (UTF-8, CRLF).

- `JSONPropFile true` works: every job wrote `<name>.property.json`
  (top-level keys `Calculation_Info`, `Calculation_Status`,
  `Calculation_Timings`, `Geometries`).
- `A_maxiter2`: ORCA prints "The optimization did not converge but reached
  the maximum number of optimization cycles", skips the requested frequency
  step and **still ends with `ORCA TERMINATED NORMALLY`**. Only the
  optimisation check catches it.
- `DefGrid1`: `AngularGrid` 4 (Lebedev-302) -> 3 (Lebedev-194), `IntAcc`
  4.388 -> 4.159, grid points 43779 -> 21816.
- `NoCOSX`: the RI setting goes from RIJCOSX to RIJ; the
  "RIJ-COSX ... on" line disappears.
- D3BJ is printed as "USING Becke-Johnson damping".
- A–D are four distinct minima (optimised O-C-C-O 58.3°, 53.5°, −63.1°,
  177.7°). B, not the MMFF minimum A, has the lowest G.
- Effect of each deviation on G: NumFreq +0.031, methanol +0.625, NoCOSX
  +0.015, DefGrid1 +0.337 kJ/mol. The single point `D_sp` lies 4.75 kJ/mol
  above optimised D in E, which led to the minimum-evidence rule for target E
  (`docs/decision_rules.md` §3).

Still open: whether ORCA 6.1's academic licence allows committing the output
files.
