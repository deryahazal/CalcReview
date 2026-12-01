# External reference files

This folder is filled by `scripts/fetch_samples.py` and is git-ignored except for
this README and `manifest.json`.

- **Real files** come from the cclib repository at a pinned commit (ORCA 6.0.1).
  Each one is verified against the SHA-256 in `manifest.json`.
- **Synthetic files** (`SYN_*`) are derived from `dvb_ir.out` by the recipes in
  `manifest.json`. They are hand-edited text, not real calculations, and are
  always reported separately from real files.

The cclib repository is BSD-3-Clause. Whether that licence covers ORCA-generated
output text has not been confirmed yet, so the files are fetched rather than
committed.

```powershell
python scripts/fetch_samples.py
```
