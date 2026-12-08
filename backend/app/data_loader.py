"""Deterministic project and fixture catalog loader with DAG validation."""

from __future__ import annotations

import copy
import json
import re
from collections import deque
from pathlib import Path
from typing import Any

BACKEND_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BACKEND_DIR / "data"
FIXTURES_DIR = DATA_DIR / "fixtures"
FIXTURE_CATALOG_PATH = FIXTURES_DIR / "fixture_catalog.json"

_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")


def _validate_opaque_id(value: str, label: str) -> str:
    """Reject empty IDs, path separators, or traversal tokens."""
    if not value or not isinstance(value, str):
        raise ValueError(f"{label} must be a non-empty string.")
    if "/" in value or "\\" in value or ".." in value or "\x00" in value:
        raise ValueError(f"Invalid {label} (path traversal rejected): {value!r}")
    if not _SAFE_ID_RE.fullmatch(value):
        raise ValueError(f"Invalid {label} format: {value!r}")
    return value


def validate_project_dag(project_data: dict[str, Any]) -> list[str]:
    """Validate project activities and materials using Kahn's topological sort.

    Rejects cycles, self-loops, unknown predecessor IDs, unknown material refs,
    and negative durations with ValueError. Returns the deterministic topological order.
    """
    if not isinstance(project_data, dict):
        raise ValueError("Project payload must be a JSON object.")

    activities = project_data.get("activities")
    materials = project_data.get("materials")
    if not isinstance(activities, dict) or not activities:
        raise ValueError("Project must contain a non-empty 'activities' mapping.")
    if not isinstance(materials, dict):
        raise ValueError("Project must contain a 'materials' mapping.")

    in_degree: dict[str, int] = {}
    dependents: dict[str, list[str]] = {aid: [] for aid in activities}

    for aid, act in activities.items():
        if not isinstance(act, dict):
            raise ValueError(f"Activity {aid!r} must be a mapping.")
        dur = act.get("dur")
        if isinstance(dur, bool) or not isinstance(dur, int) or dur < 0:
            raise ValueError(f"Activity {aid!r} has invalid/negative duration: {dur!r}")

        mat = act.get("mat")
        if mat is not None and mat not in materials:
            raise ValueError(f"Activity {aid!r} references unknown material {mat!r}.")

        preds = act.get("preds", [])
        if not isinstance(preds, list):
            raise ValueError(f"Activity {aid!r} 'preds' must be a list.")

        unique_preds: set[str] = set()
        for pred in preds:
            if pred == aid:
                raise ValueError(f"Self-loop detected on activity {aid!r}.")
            if pred not in activities:
                raise ValueError(f"Activity {aid!r} references unknown predecessor {pred!r}.")
            if pred not in unique_preds:
                unique_preds.add(pred)
                dependents[pred].append(aid)

        in_degree[aid] = len(unique_preds)

    ready = deque(sorted(aid for aid, deg in in_degree.items() if deg == 0))
    topo_order: list[str] = []

    while ready:
        current = ready.popleft()
        topo_order.append(current)
        for dep in sorted(dependents[current]):
            in_degree[dep] -= 1
            if in_degree[dep] == 0:
                ready.append(dep)

    if len(topo_order) != len(activities):
        remaining = sorted(aid for aid, deg in in_degree.items() if deg > 0)
        raise ValueError(f"Cycle detected in project activity DAG involving: {remaining}")

    return topo_order


def load_project_file(path: str | Path) -> dict[str, Any]:
    """Load, validate, and return a deep-copied project dictionary from disk."""
    file_path = Path(path)
    if not file_path.is_file():
        raise FileNotFoundError(f"Project file not found: {file_path}")

    raw = json.loads(file_path.read_text(encoding="utf-8"))
    validate_project_dag(raw)
    return copy.deepcopy(raw)


def load_project(project_id: str = "indus_dc1") -> dict[str, Any]:
    """Load and validate a registered project JSON by opaque project_id."""
    safe_id = _validate_opaque_id(project_id, "project_id")
    candidate = (DATA_DIR / f"{safe_id}.json").resolve()
    if not candidate.is_relative_to(DATA_DIR.resolve()):
        raise ValueError(f"Invalid project_id path: {project_id!r}")
    return load_project_file(candidate)


def list_projects() -> list[str]:
    """List valid project IDs available in backend/data/."""
    if not DATA_DIR.is_dir():
        return []
    projects: list[str] = []
    for path in sorted(DATA_DIR.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and "activities" in data and "materials" in data:
                validate_project_dag(data)
                projects.append(path.stem)
        except (OSError, json.JSONDecodeError, ValueError):
            continue
    return projects


def load_fixture_catalog() -> dict[str, dict[str, Any]]:
    """Load backend/data/fixtures/fixture_catalog.json as a dict keyed by fixture_id."""
    if not FIXTURE_CATALOG_PATH.is_file():
        raise FileNotFoundError(f"Fixture catalog not found: {FIXTURE_CATALOG_PATH}")

    raw = json.loads(FIXTURE_CATALOG_PATH.read_text(encoding="utf-8"))
    catalog: dict[str, dict[str, Any]] = {}

    if isinstance(raw, list):
        for entry in raw:
            if isinstance(entry, dict) and entry.get("fixture_id"):
                fid = str(entry["fixture_id"])
                catalog[fid] = copy.deepcopy(entry)
    elif isinstance(raw, dict):
        items = raw.get("items") or raw.get("fixtures")
        if isinstance(items, list):
            for entry in items:
                if isinstance(entry, dict) and entry.get("fixture_id"):
                    fid = str(entry["fixture_id"])
                    catalog[fid] = copy.deepcopy(entry)
        elif isinstance(items, dict):
            for fid, entry in items.items():
                if isinstance(entry, dict):
                    copied = copy.deepcopy(entry)
                    copied.setdefault("fixture_id", fid)
                    catalog[str(fid)] = copied
        else:
            for fid, entry in raw.items():
                if isinstance(entry, dict):
                    copied = copy.deepcopy(entry)
                    copied.setdefault("fixture_id", fid)
                    catalog[str(fid)] = copied
    else:
        raise ValueError("Fixture catalog must be a JSON list or object.")

    return catalog


def _resolve_safe_fixture_path(filename: str) -> Path:
    """Resolve a catalog filename safely within FIXTURES_DIR."""
    if not filename or "/" in filename or "\\" in filename or ".." in filename or "\x00" in filename:
        raise ValueError(f"Unsafe fixture filename: {filename!r}")
    fixtures_root = FIXTURES_DIR.resolve()
    resolved = (fixtures_root / filename).resolve()
    if not resolved.is_relative_to(fixtures_root):
        raise ValueError(f"Fixture path escapes fixtures directory: {filename!r}")
    return resolved


def resolve_fixture(fixture_id: str) -> dict[str, Any]:
    """Safely look up a fixture by opaque ID, rejecting path traversal."""
    safe_id = _validate_opaque_id(fixture_id, "fixture_id")
    catalog = load_fixture_catalog()
    if safe_id not in catalog:
        raise KeyError(f"Unknown fixture_id: {safe_id!r}")

    entry = copy.deepcopy(catalog[safe_id])
    filename = entry.get("filename")
    if filename:
        entry["path"] = str(_resolve_safe_fixture_path(str(filename)))
    transcript_filename = entry.get("transcript_filename")
    if transcript_filename:
        entry["transcript_path"] = str(_resolve_safe_fixture_path(str(transcript_filename)))
    return entry
