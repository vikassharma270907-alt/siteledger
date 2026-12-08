"""Catch-by dates for SiteLedger.

A material's catch-by date is the last day a problem with it can be found and still be
fixed without moving handover:

    catch_by_day = latest_start(first activity that needs the material) - fix_days

``fix_days`` is a recorded, sourced assumption: the days from finding a problem to having a
usable replacement or corrected unit on site. When the catch-by date falls before the
material arrives, a gate check can still find the problem but cannot protect handover, so the
check has to happen at the source (pre-shipment nameplate photo or factory test record).

Everything here is read-only deterministic CPM math. The handover impact of finding the
problem at the gate is computed by a full CPM recompute, not by the formula alone.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

from app import data_loader
from app.cpm_engine import solve_cpm
from app.models import CatchByItem, CatchByPlanResponse, Citation

ASSUMPTIONS_DOCUMENT = "assumptions/catch_by.json"
ASSUMPTIONS_PATH = data_loader.DATA_DIR / "assumptions" / "catch_by.json"


def load_fix_assumptions(project_id: str, path: Path | None = None) -> dict[str, dict[str, Any]]:
    """Return recorded fix-time assumptions for a project, or an empty mapping when none exist."""
    safe_id = data_loader._validate_opaque_id(project_id, "project_id")
    source = Path(path) if path else ASSUMPTIONS_PATH
    if not source.is_file():
        return {}
    raw = json.loads(source.read_text(encoding="utf-8"))
    projects = raw.get("projects", {}) if isinstance(raw, dict) else {}
    entry = projects.get(safe_id, {}) if isinstance(projects, dict) else {}
    return copy.deepcopy(entry) if isinstance(entry, dict) else {}


def _validated_fix_days(material_id: str, entry: Any) -> int:
    fix_days = entry.get("fix_days") if isinstance(entry, dict) else None
    if isinstance(fix_days, bool) or not isinstance(fix_days, int) or fix_days < 0:
        raise ValueError(
            f"Fix-time assumption for {material_id!r} must be a non-negative integer, got {fix_days!r}."
        )
    return fix_days


def compute_catch_by_items(
    activities: dict,
    materials: dict,
    fix_assumptions: dict[str, dict[str, Any]],
    *,
    daily_delay_cost_usd: float,
    as_of_day: int | None = None,
    project_document: str = "project.json",
    assumptions_document: str = ASSUMPTIONS_DOCUMENT,
) -> tuple[int, list[CatchByItem]]:
    """Compute catch-by dates for every material the schedule consumes."""
    topo_order = data_loader.validate_project_dag({"activities": activities, "materials": materials})
    unknown = sorted(set(fix_assumptions) - set(materials))
    if unknown:
        raise ValueError(f"Fix-time assumptions reference unknown materials: {unknown}")

    base_etas = {mid: int(mat.get("eta", 0)) for mid, mat in materials.items()}
    baseline_handover, _, _, ls, _, _, _ = solve_cpm(activities, base_etas)

    # The first activity that needs a material is the consuming activity with the earliest latest start.
    needed_by: dict[str, str] = {}
    for aid in topo_order:
        mid = activities[aid].get("mat")
        if mid is not None and (mid not in needed_by or ls[aid] < ls[needed_by[mid]]):
            needed_by[mid] = aid

    items: list[CatchByItem] = []
    for mid, aid in needed_by.items():
        mat = materials[mid]
        arrival = base_etas[mid]
        latest_start = int(ls[aid])
        activity_name = str(activities[aid].get("name", aid))
        po_id = str(mat.get("po_id", ""))
        citations = [
            Citation(
                kind="schedule_db",
                document=project_document,
                quote=(
                    f"{aid} {activity_name}: latest start Day {latest_start} "
                    f"(CPM backward pass, baseline handover Day {baseline_handover})"
                ),
            ),
            Citation(
                kind="schedule_db",
                document=project_document,
                quote=f"{mid} {po_id} arrives Day {arrival}".replace("  ", " "),
            ),
        ]
        common: dict[str, Any] = {
            "material_id": mid,
            "material_name": str(mat.get("csi_title", mat.get("name", mid))),
            "po_id": po_id,
            "activity_id": aid,
            "activity_name": activity_name,
            "arrival_day": arrival,
            "latest_start_day": latest_start,
        }

        entry = fix_assumptions.get(mid)
        if entry is None:
            items.append(
                CatchByItem(
                    **common,
                    status="NO_FIX_DATA",
                    needs_human=True,
                    recommended_action=(
                        "No fix time on record. Add a vendor-quoted fix time to compute a catch-by date."
                    ),
                    citations=citations,
                )
            )
            continue

        fix_days = _validated_fix_days(mid, entry)
        problem = str(entry.get("problem", "")).strip() or None
        citations.append(
            Citation(
                kind="assumption",
                document=assumptions_document,
                quote=(
                    f"{mid} fix_days={fix_days}: {problem or 'unspecified problem'} "
                    f"(source: {entry.get('source', 'unspecified')})"
                ),
            )
        )

        catch_by_day = latest_start - fix_days
        gate_margin = catch_by_day - arrival
        gate_etas = dict(base_etas)
        gate_etas[mid] = arrival + fix_days
        handover_at_gate = int(solve_cpm(activities, gate_etas)[0])
        slip = max(0, handover_at_gate - baseline_handover)
        days_left = None if as_of_day is None else catch_by_day - as_of_day

        if as_of_day is not None and as_of_day > catch_by_day:
            status = "WINDOW_CLOSED"
            action = (
                f"Catch-by date Day {catch_by_day} has passed (as of Day {as_of_day}). A problem found now "
                "moves handover; confirm this unit's condition with the vendor now."
            )
        elif gate_margin < 0:
            status = "GATE_TOO_LATE"
            if catch_by_day < 0:
                action = (
                    f"A {fix_days}-day fix cannot finish before the latest start (Day {latest_start}) even if "
                    "the problem is found on Day 0; plan recovery now."
                )
            else:
                action = (
                    f"Check at the source before Day {catch_by_day}: request the vendor's pre-shipment nameplate "
                    "photo or factory test record and run verify_delivery_photo on it. A gate check on arrival "
                    f"(Day {arrival}) is {-gate_margin} day(s) too late."
                )
        else:
            status = "IN_TIME"
            action = f"Gate check on arrival (Day {arrival}) is in time, with {gate_margin} day(s) to spare."

        items.append(
            CatchByItem(
                **common,
                fix_days=fix_days,
                problem=problem,
                catch_by_day=catch_by_day,
                gate_margin_days=gate_margin,
                days_left=days_left,
                status=status,
                handover_day_if_found_at_gate=handover_at_gate,
                slip_days_if_found_at_gate=slip,
                exposure_usd_if_found_at_gate=round(slip * float(daily_delay_cost_usd), 2),
                needs_human=(status != "IN_TIME"),
                recommended_action=action,
                citations=citations,
            )
        )

    items.sort(
        key=lambda item: (
            item.catch_by_day is None,
            item.gate_margin_days if item.gate_margin_days is not None else 0,
            item.latest_start_day,
            item.material_id,
        )
    )
    return int(baseline_handover), items


def run_catch_by_plan(project_id: str = "indus_dc1", as_of_day: int | None = None) -> CatchByPlanResponse:
    """Load a registered project and its recorded fix times, then compute catch-by dates."""
    project_data = data_loader.load_project(project_id)
    effective_id = str(project_data.get("project_id", project_id))
    daily = float(project_data.get("daily_delay_cost_usd", 180000.0))
    baseline, items = compute_catch_by_items(
        project_data["activities"],
        project_data["materials"],
        load_fix_assumptions(effective_id),
        daily_delay_cost_usd=daily,
        as_of_day=as_of_day,
        project_document=f"{effective_id}.json",
    )
    return CatchByPlanResponse(
        project_id=effective_id,
        as_of_day=as_of_day,
        baseline_handover_day=baseline,
        daily_delay_cost_usd=daily,
        assumption_source=str(project_data.get("assumption_source", "")),
        items=items,
    )
