"""Loading and checking study definitions (schemas/study.schema.json)."""

from __future__ import annotations

import json
from functools import lru_cache
from importlib import resources
from pathlib import Path
from typing import Any

import yaml
from jsonschema import Draft202012Validator


class StudyError(ValueError):
    """A study file that cannot be used. ``problems`` lists every problem found."""

    def __init__(self, problems: list[str]):
        super().__init__("; ".join(problems))
        self.problems = problems


@lru_cache(maxsize=1)
def study_schema() -> dict[str, Any]:
    text = resources.files("calcreview").joinpath("schemas/study.schema.json").read_text(encoding="utf-8")
    return json.loads(text)


def _location(path) -> str:
    parts = []
    for p in path:
        parts.append(f"[{p}]" if isinstance(p, int) else (f".{p}" if parts else str(p)))
    return "".join(parts) or "(top level)"


def study_problems(study: Any) -> list[str]:
    """Every problem of a parsed study: schema errors first, then cross-field checks."""
    validator = Draft202012Validator(study_schema())
    errors = sorted(validator.iter_errors(study), key=lambda e: (list(map(str, e.path)), e.message))
    problems = [f"{_location(e.path)}: {e.message}" for e in errors]
    if problems or not isinstance(study, dict):
        return problems
    ids = [r["id"] for r in study["records"]]
    seen: set[str] = set()
    for rid in ids:
        if rid in seen:
            problems.append(f"records: id {rid!r} is used more than once")
        seen.add(rid)
    ref = study["reference"]
    if ref != "lowest_eligible" and ref not in ids:
        problems.append(f"reference: {ref!r} is not a record id (use one of {ids} or 'lowest_eligible')")
    return problems


def load_study(path: Path) -> dict[str, Any]:
    """Read and check a study YAML file. Raises StudyError listing every problem."""
    try:
        study = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise StudyError([f"not valid YAML: {exc}"]) from exc
    problems = study_problems(study)
    if problems:
        raise StudyError(problems)
    return study
