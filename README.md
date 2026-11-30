# CalcReview

Auditable relative-energy tables from ORCA outputs.

## Abstract

CalcReview examines a set of ORCA outputs before their energies are compared.
For every record it extracts the computational protocol (method, basis set,
dispersion, integral approximations, grid, solvation model, Hessian method and
thermochemistry settings), ties each value to its source line, and decides
whether the record may enter a relative-energy ranking for the declared
purpose. Excluded records are reported with the fields and lines responsible.

## Motivation

Protocol differences that alter relative energies often leave no trace in the
final table. In our tests, a change of dielectric function shifted ΔE by
1.56 kJ/mol, a numerical instead of an analytic Hessian shifted ΔG by
1.73 kJ/mol, and a single point on an unoptimised geometry was ranked
4.75 kJ/mol too high. GoodVibes 4.4.0 (`--check`) reported neither of the
first two differences.

## Usage

```powershell
py -m pip install -e .
py scripts/fetch_samples.py
```

`fetch_samples.py` downloads the ORCA reference outputs used by the example
and the tests from the cclib repository and verifies their SHA-256 hashes.

```python
from pathlib import Path
import yaml
from calcreview import audit

study = yaml.safe_load(Path("examples/study.example.yml").read_text())
files = [Path("data/external") / r["file"] for r in study["records"]]
result = audit(files, study)
```

The study file declares the purpose, the target energy (E or G) and the
reference record; see [schemas/study.schema.json](schemas/study.schema.json)
and [docs/decision_rules.md](docs/decision_rules.md).

## Citation

```bibtex
@software{calcreview,
  title   = {CalcReview: auditable relative-energy tables from ORCA outputs},
  author  = {{The CalcReview contributors}},
  year    = {2026},
  version = {0.0.1}
}
```

## License

BSD-3-Clause.
