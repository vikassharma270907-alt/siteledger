"""Catch-by dates: detection deadlines checked against full CPM recomputes."""

from __future__ import annotations

import random

import pytest
from fastapi.testclient import TestClient
from mcp import Client

from app import catch_by
from app.cpm_engine import simulate_cascade, solve_cpm
from app.data_loader import load_project
from app.models import CatchByPlanResponse

# material: (arrival, latest start, fix days, catch-by, gate margin, status, handover if found at gate, exposure)
EXPECTED_INDUS_DC1 = {
    "MAT-MVSWG": (50, 62, 14, 48, -2, "GATE_TOO_LATE", 126, 360_000.0),
    "MAT-BUSWAY": (64, 68, 6, 62, -2, "GATE_TOO_LATE", 126, 360_000.0),
    "MAT-GEN": (55, 64, 15, 49, -6, "GATE_TOO_LATE", 130, 1_080_000.0),
    "MAT-CDU": (56, 78, 12, 66, 10, "IN_TIME", 124, 0.0),
}


def _by_material(plan: CatchByPlanResponse) -> dict:
    return {item.material_id: item for item in plan.items}


def test_indus_dc1_catch_by_dates_match_demo_scenarios() -> None:
    plan = catch_by.run_catch_by_plan(project_id="indus_dc1")
    assert plan.baseline_handover_day == 124
    items = _by_material(plan)
    for mid, (arrival, latest_start, fix, catch_by_day, margin, status, handover, exposure) in EXPECTED_INDUS_DC1.items():
        item = items[mid]
        assert item.arrival_day == arrival
        assert item.latest_start_day == latest_start
        assert item.fix_days == fix
        assert item.catch_by_day == catch_by_day
        assert item.gate_margin_days == margin
        assert item.status == status
        assert item.handover_day_if_found_at_gate == handover
        assert item.exposure_usd_if_found_at_gate == pytest.approx(exposure)
        assert item.needs_human is (status != "IN_TIME")
        assert {c.kind for c in item.citations} == {"schedule_db", "assumption"}


def test_gate_impact_matches_existing_cascade_engine() -> None:
    project = load_project("indus_dc1")
    items = _by_material(catch_by.run_catch_by_plan(project_id="indus_dc1"))
    for mid in EXPECTED_INDUS_DC1:
        cascade = simulate_cascade(project["activities"], project["materials"], mid, items[mid].fix_days)
        assert cascade.new_handover_day == items[mid].handover_day_if_found_at_gate


def test_materials_without_fix_time_are_flagged_not_guessed() -> None:
    items = _by_material(catch_by.run_catch_by_plan(project_id="indus_dc1"))
    for mid in ("MAT-STEEL", "MAT-XFMR", "MAT-UPS", "MAT-CABLE"):
        item = items[mid]
        assert item.status == "NO_FIX_DATA"
        assert item.catch_by_day is None
        assert item.handover_day_if_found_at_gate is None
        assert item.needs_human is True


def test_as_of_day_closes_the_window_after_catch_by() -> None:
    items = _by_material(catch_by.run_catch_by_plan(project_id="indus_dc1", as_of_day=60))
    assert items["MAT-MVSWG"].status == "WINDOW_CLOSED"
    assert items["MAT-MVSWG"].days_left == -12
    assert items["MAT-GEN"].status == "WINDOW_CLOSED"
    assert items["MAT-BUSWAY"].status == "GATE_TOO_LATE"
    assert items["MAT-BUSWAY"].days_left == 2
    assert items["MAT-CDU"].status == "IN_TIME"
    assert items["MAT-CDU"].days_left == 6


def test_unseen_holdout_project_without_fix_data_is_flagged() -> None:
    plan = catch_by.run_catch_by_plan(project_id="holdout_chiller_ch01")
    (item,) = plan.items
    assert item.material_id == "MAT-CHILLER"
    assert item.status == "NO_FIX_DATA"
    assert item.needs_human is True


def test_unseen_holdout_project_with_supplied_fix_time() -> None:
    project = load_project("holdout_chiller_ch01")
    baseline, items = catch_by.compute_catch_by_items(
        project["activities"],
        project["materials"],
        {"MAT-CHILLER": {"fix_days": 4, "problem": "test-supplied", "source": "test"}},
        daily_delay_cost_usd=float(project["daily_delay_cost_usd"]),
    )
    (item,) = items
    assert baseline == 42
    assert item.latest_start_day == 14
    assert item.catch_by_day == 10
    assert item.gate_margin_days == -4
    assert item.status == "GATE_TOO_LATE"
    assert item.handover_day_if_found_at_gate == 46
    assert item.exposure_usd_if_found_at_gate == pytest.approx(500_000.0)


def test_invalid_or_unknown_fix_assumptions_are_rejected() -> None:
    project = load_project("indus_dc1")
    with pytest.raises(ValueError):
        catch_by.compute_catch_by_items(
            project["activities"], project["materials"], {"MAT-NOPE": {"fix_days": 3}}, daily_delay_cost_usd=1.0
        )
    with pytest.raises(ValueError):
        catch_by.compute_catch_by_items(
            project["activities"], project["materials"], {"MAT-CDU": {"fix_days": -1}}, daily_delay_cost_usd=1.0
        )


def _random_project(rng: random.Random) -> tuple[dict, dict]:
    materials = {f"M{j}": {"eta": rng.randint(0, 60), "po_id": f"PO-{j}"} for j in range(rng.randint(1, 5))}
    activities: dict = {}
    for i in range(rng.randint(2, 14)):
        earlier = list(activities)
        activities[f"A{i:02d}"] = {
            "name": f"Activity {i}",
            "dur": rng.randint(0, 20),
            "preds": sorted(rng.sample(earlier, k=min(len(earlier), rng.randint(0, 3)))),
            "mat": rng.choice([None, *materials]),
        }
    return activities, materials


def test_catch_by_is_exact_on_random_schedules() -> None:
    """Found on the catch-by day, handover holds; found one day later, handover moves exactly one day."""
    rng = random.Random(20261208)
    checked = 0
    for _ in range(300):
        activities, materials = _random_project(rng)
        consumed = sorted({a["mat"] for a in activities.values() if a["mat"]})
        fixes = {mid: {"fix_days": rng.randint(0, 30), "source": "random test"} for mid in consumed}
        baseline, items = catch_by.compute_catch_by_items(activities, materials, fixes, daily_delay_cost_usd=1.0)
        base_etas = {mid: mat["eta"] for mid, mat in materials.items()}
        assert baseline == solve_cpm(activities, base_etas)[0]
        for item in items:
            etas = dict(base_etas)
            etas[item.material_id] = item.catch_by_day + item.fix_days
            assert solve_cpm(activities, etas)[0] == baseline
            etas[item.material_id] += 1
            assert solve_cpm(activities, etas)[0] == baseline + 1
            assert item.slip_days_if_found_at_gate == max(0, item.arrival_day + item.fix_days - item.latest_start_day)
            checked += 1
    assert checked > 200


@pytest.mark.anyio
async def test_mcp_client_plan_catch_by_dates() -> None:
    from app.mcp_server import mcp

    async with Client(mcp) as client:
        tools = {t.name: t for t in (await client.list_tools()).tools}
        assert tools["plan_catch_by_dates"].output_schema is not None
        res = await client.call_tool("plan_catch_by_dates", {"project_id": "indus_dc1"})
        assert not res.is_error
        plan = CatchByPlanResponse.model_validate(res.structured_content)
        assert plan.items[0].material_id == "MAT-GEN"
        assert plan.items[0].catch_by_day == 49


def test_rest_catch_by_endpoint() -> None:
    from app.main import app

    client = TestClient(app)
    resp = client.get("/api/catch-by", params={"project_id": "indus_dc1", "as_of_day": 40})
    assert resp.status_code == 200
    plan = CatchByPlanResponse.model_validate(resp.json())
    assert plan.as_of_day == 40
    assert [item.material_id for item in plan.items[:3]] == ["MAT-GEN", "MAT-MVSWG", "MAT-BUSWAY"]
    assert client.get("/api/catch-by", params={"project_id": "../etc"}).status_code in (400, 404)
