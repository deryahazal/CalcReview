"""Fetch the pinned third-party ORCA reference files and build the synthetic variants.

Usage:
    python scripts/fetch_samples.py            # download + verify + build synthetic files
    python scripts/fetch_samples.py --verify   # only verify what is already on disk

Files land in data/external/ (git-ignored). Every real file is checked against the
SHA-256 in data/external/manifest.json; a mismatch is an error, never a warning.
Synthetic files are derived deterministically and also hash-checked once recorded.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXTERNAL = ROOT / "data" / "external"
MANIFEST = EXTERNAL / "manifest.json"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def download(url: str, dest: Path) -> None:
    with urllib.request.urlopen(url, timeout=60) as resp:  # noqa: S310 - fixed https URL from the manifest
        dest.write_bytes(resp.read())


def build_synthetic(entry: dict, src: Path, dest: Path) -> None:
    lines = src.read_bytes().split(b"\n")
    recipe, args = entry["recipe"], entry["args"]
    if recipe == "keep_first_lines":
        out = b"\n".join(lines[: args["n"]]) + b"\n"
    elif recipe == "replace_line":
        idx = args["line"] - 1
        if lines[idx].decode() != args["old"]:
            raise SystemExit(f"{entry['name']}: line {args['line']} of {src.name} is not the expected text")
        lines[idx] = args["new"].encode()
        out = b"\n".join(lines)
    elif recipe == "crlf":
        out = b"\r\n".join(lines)
    else:
        raise SystemExit(f"unknown recipe {recipe!r}")
    dest.write_bytes(out)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--verify", action="store_true", help="do not download; only check hashes")
    args = ap.parse_args()

    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    EXTERNAL.mkdir(parents=True, exist_ok=True)
    problems = 0

    for entry in manifest["files"]:
        dest = EXTERNAL / entry["name"]
        if not dest.exists() and not args.verify:
            url = f"{manifest['sources'][entry['source']]['raw_base']}/{entry['name']}"
            print(f"download {entry['name']}")
            download(url, dest)
        if not dest.exists():
            print(f"MISSING  {entry['name']}")
            problems += 1
        elif sha256(dest) != entry["sha256"]:
            print(f"BAD HASH {entry['name']}")
            problems += 1
        else:
            print(f"ok       {entry['name']}")

    for entry in manifest["synthetic"]:
        src, dest = EXTERNAL / entry["derived_from"], EXTERNAL / entry["name"]
        if not args.verify and src.exists():
            build_synthetic(entry, src, dest)
        if not dest.exists():
            print(f"MISSING  {entry['name']} (synthetic)")
            problems += 1
            continue
        digest = sha256(dest)
        if entry["sha256"] is None:
            print(f"unpinned {entry['name']} (synthetic) sha256={digest}")
        elif digest != entry["sha256"]:
            print(f"BAD HASH {entry['name']} (synthetic)")
            problems += 1
        else:
            print(f"ok       {entry['name']} (synthetic)")

    if problems:
        print(f"{problems} problem(s)", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
