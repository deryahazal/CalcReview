from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
EXTERNAL = ROOT / "data" / "external"
GOLDEN = ROOT / "tests" / "golden"
SCHEMAS = ROOT / "schemas"


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def golden_cases() -> list[Path]:
    return sorted((GOLDEN / "cases").glob("*.json"))


def golden_files() -> list[Path]:
    return sorted((GOLDEN / "files").glob("*.json"))


@pytest.fixture(scope="session")
def external_dir() -> Path:
    manifest = load_json(EXTERNAL / "manifest.json")
    names = [f["name"] for f in manifest["files"]] + [s["name"] for s in manifest["synthetic"]]
    missing = [n for n in names if not (EXTERNAL / n).exists()]
    if missing:
        pytest.skip(f"reference files missing ({len(missing)}); run: py scripts/fetch_samples.py")
    return EXTERNAL
