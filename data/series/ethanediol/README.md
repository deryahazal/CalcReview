# 1,2-Ethanediol conformer series

The project's own demo data set: four conformers of 1,2-ethanediol computed with
one reference protocol, plus six records that each differ from it in one
deliberate way. All outputs will be **real ORCA calculations**, not edited text.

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
py -m pip install -e ".[series]"
py scripts/make_series_inputs.py
```

## Running the series (ORCA 6.1.1, done by the user)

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

`runs/` is git-ignored. After the run, copy the `*.out` and `*.property.json`
files you want to keep into `outputs/`, then fill in the relative energies in
`answer_key.json` and set `reviewed_by_human` to `true` once checked.

## To confirm on the first run

- `JSONPropFile true` in `%output` is taken from the ORCA 6.1 manual; check
  that the `.property.json` file is written.
- What ORCA does after the non-converged optimisation in `A_maxiter2`
  (whether the frequency step still runs, and whether the job ends with
  "ORCA TERMINATED NORMALLY").
- Which grid lines change with `DefGrid1`, and what `NoCOSX` turns the RI
  setting into for B3LYP.
- Whether any two of A–D optimise to the same minimum.
- Whether ORCA 6.1's academic licence allows committing the output files.
