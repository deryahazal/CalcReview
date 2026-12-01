# Protocol fingerprint dictionary (draft v0.1)

Every ORCA record gets one normalised **protocol fingerprint**. Two records may
be ranked together only if their fingerprints agree on every field the study
holds fixed. The "why excluded?" view in the report is the field-by-field
difference between a record and the reference, with source lines.

Each field value is stored together with its **origin**:

| Origin | Meaning |
|---|---|
| `output_line` | Read from a specific line of the ORCA output (line number + quote kept). |
| `property_json` | Read from `*.property.json` (ORCA 6.1+). Planned, not read yet. |
| `input_echo` | Read from the echoed input block (`\|  1> ! ...`). Shows what was *asked*, not what was *done*. |
| `user` | Declared in `study.yml` (`expected_protocol`). Shown next to the observed values in the report; never overrides an observation. |
| `version_default` | Inferred from the documented default of that ORCA version. Always shown as an assumption. |

Absence is never silently filled: a field the output does not print is `null`
with origin `not_found`, plus the section and line range that was searched.

## Fields

| Field | Example values | Where it is read (ORCA 6.0.1 evidence) |
|---|---|---|
| `program.version` | `6.0.1` | `Program Version 6.0.1 - RELEASE -` (line ~54) |
| `termination.normal` | `true` / `false` | `****ORCA TERMINATED NORMALLY****` (last lines) |
| `job.type` | `SP`, `Opt`, `Freq`, `Opt+Freq` | input echo keywords; presence of optimisation / frequency sections |
| `scf.converged` | `true` / `false` | `SCF CONVERGED AFTER n CYCLES` in the final electronic step |
| `scf.convergence_level` | `TightSCF`, default | input echo keyword |
| `geometry.optimization` | `not_requested`, `converged`, `not_converged` | optimisation convergence message (normal termination alone is not enough) |
| `molecule.charge` | `0` | `Total Charge Charge .... 0` |
| `molecule.multiplicity` | `1` | `Multiplicity Mult .... 1` |
| `molecule.formula` | `C10H10` | coordinates block |
| `method.hamiltonian` | `HF`, `DFT` | `Ab initio Hamiltonian Method .... Hartree-Fock(GTOs)` / functional block |
| `method.functional` | `B3LYP` | `Exchange Functional` + `Correlation Functional` lines, input echo |
| `basis.orbital` | `STO-3G`, `def2-SVP` | `Your calculation utilizes the basis: ...` |
| `dispersion` | `none`, `D3BJ`, `D4` | dispersion correction block |
| `approx.ri` | `none`, `RIJ`, `RIJCOSX` | `RI-approximation to the Coulomb term is turned on`, `RIJ-COSX (HFX calculated with COS-X)).... on` |
| `basis.auxiliary` | `def2/J` | auxiliary basis lines |
| `grid.angular_max` | `4 (Lebedev-302)` | `Angular Grid (max. ang.) AngularGrid ... 4 (Lebedev-302)` (first occurrence = XC grid; later ones are COSX grids) |
| `solvation.model` | `none`, `CPCM`, `SMD` | CPCM block; `SMD-CDS solvent descriptors:` marks SMD |
| `solvation.epsilon_function` | `CPCM`, `COSMO` | `Epsilon function type ... COSMO` |
| `solvation.solvent` | `CUSTOM`, `TOLUENE` | `Solvent: ... TOLUENE` |
| `solvation.epsilon` | `2.3741` | `Epsilon ... 2.3741` |
| `solvation.refrac` | `1.4970` | `Refrac ... 1.4970` |
| `energy.E_final` | Eh | `FINAL SINGLE POINT ENERGY` of the step the record refers to |
| `energy.G` | Eh | `Final Gibbs free energy ... Eh` |
| `energy.G_minus_Eel` | Eh | `G-E(el) ... Eh` (stored separately; never re-added to G) |
| `thermo.hessian_method` | `analytic`, `numerical` | `SCF Hessian ... YES` vs `ORCA NUMERICAL FREQUENCIES` / `SCF Hessian ... NO` |
| `stationary_point.n_imaginary` | `0` | `VIBRATIONAL FREQUENCIES` block, negative entries / `***imaginary mode***` |
| `stationary_point.lowest_mode_cm` | `43.87` | first non-zero entry of the frequency block |
| `thermo.temperature_K` | `298.15` | `Temperature ... 298.15 K` |
| `thermo.pressure_atm` | `1.00` | `Pressure ... 1.00 atm` |
| `thermo.entropy_model` | `QRRHO-Grimme`, `RRHO` | `Vibrational entropy computed according to the QRRHO of S. Grimme` |
| `thermo.program` | `ORCA`, `GoodVibes 4.4.0` | who produced the G value (v1: GoodVibes JSON input) |

## Traps already seen in real files

- **Contributor banner.** ORCA prints contributor names with keywords such as
  "COSX", "RIJCOSX", "SMD" and "SCF Hessian" near the top (lines ~60-120).
  These are never evidence of a setting.
- **Same input line, different protocol.** All three water files echo
  `! HF NOCOSX NORI STO-3G TightSCF SP CPCM`; they differ in `%cpcm` block
  settings (`fepstype`, `smd`). The input keyword line alone is not enough.
- **Defaults are active settings.** `dvb_ir.out` asks only for
  `b3lyp sto-3g usesym freq`, yet the output reports RIJCOSX "on". The
  fingerprint records the active setting, not the keyword.
- **Several grids.** The first `Angular Grid` line is the XC grid; the later
  ones belong to the COSX grids.
- **Numerical frequencies change other thresholds.** `dvb_raman.out`
  (`numfreq`) also has a tighter `TPreSel` than `dvb_ir.out`.
