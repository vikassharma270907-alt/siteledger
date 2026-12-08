"""Deterministic CPM forward/backward pass, Scenarios S1-S4, Risk Radar, and DAG tests."""

from __future__ import annotations

import copy
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import REPO_ROOT


def test_baseline_handover_and_critical_path() -> None:
    """Baseline handover on indus_dc1 must be Day 124 along A01->A03->A07->A08->A10->A11->A12."""
    from app.cpm_engine import build_baseline_bars, solve_cpm
    from app.data_loader import load_project

    project = load_project("indus_dc1")
    activities = project["activities"]
    materials = project["materials"]
    mat_etas = {mat_id: mat["eta"] for mat_id, mat in materials.items()}

    handover, es, ef, ls, lf, tf, crit_path = solve_cpm(activities, mat_etas)
    assert handover == 124
    assert crit_path == ["A01", "A03", "A07", "A08", "A10", "A11", "A12"]
    assert es["A01"] == 0 and ef["A01"] == 20
    assert ef["A12"] == 124 and lf["A12"] == 124
    assert all(tf[aid] == 0 for aid in crit_path)

    bar_handover, bar_crit, bars = build_baseline_bars(activities, materials)
    assert bar_handover == 124
    assert bar_crit == crit_path
    assert len(bars) == 12
    crit_from_bars = [b.activity_id for b in bars if b.is_baseline_critical]
    assert crit_from_bars == crit_path


def test_scenario_s1_mvswg_14d() -> None:
    """S1: MAT-MVSWG +14d -> Day 126 (+2d), $360k exposure, expedite 2d for $36k -> $324k net saved."""
    from app.cpm_engine import simulate_cascade
    from app.data_loader import load_project

    project = load_project("indus_dc1")
    res = simulate_cascade(
        project["activities"],
        project["materials"],
        material_id="MAT-MVSWG",
        extra_delay_days=14,
        daily_delay_cost_usd=project["daily_delay_cost_usd"],
        assumption_source=project["assumption_source"],
    )

    assert res.baseline_handover_day == 124
    assert res.new_handover_day == 126
    assert res.net_slip_days == 2
    assert res.financial_exposure_usd == pytest.approx(360_000.0)
    assert res.recovery_cost_usd == pytest.approx(36_000.0)
    assert res.net_savings_usd == pytest.approx(324_000.0)
    assert res.unrecovered_days == 0
    assert len(res.activity_bars) == 12
    assert len(res.recovery_options) >= 1
    best = res.recovery_options[0]
    assert best.recover_days == 2
    assert best.recovery_cost_usd == pytest.approx(36_000.0)
    assert best.net_savings_usd == pytest.approx(324_000.0)
    assert best.resulting_handover_day == 124


def test_scenario_s2_busway_6d() -> None:
    """S2: MAT-BUSWAY +6d -> Day 126 (+2d), $360k exposure, expedite 2d for $13k -> $347k net saved."""
    from app.cpm_engine import simulate_cascade
    from app.data_loader import load_project

    project = load_project("indus_dc1")
    res = simulate_cascade(
        project["activities"],
        project["materials"],
        material_id="MAT-BUSWAY",
        extra_delay_days=6,
        daily_delay_cost_usd=project["daily_delay_cost_usd"],
    )

    assert res.baseline_handover_day == 124
    assert res.new_handover_day == 126
    assert res.net_slip_days == 2
    assert res.financial_exposure_usd == pytest.approx(360_000.0)
    assert res.recovery_cost_usd == pytest.approx(13_000.0)
    assert res.net_savings_usd == pytest.approx(347_000.0)
    assert res.unrecovered_days == 0


def test_scenario_s3_generator_15d() -> None:
    """S3: MAT-GEN +15d -> Day 130 (+6d), $1,080k exposure, expedite 5d for $110k -> $790k net saved, 1d unrecovered."""
    from app.cpm_engine import simulate_cascade
    from app.data_loader import load_project

    project = load_project("indus_dc1")
    res = simulate_cascade(
        project["activities"],
        project["materials"],
        material_id="MAT-GEN",
        extra_delay_days=15,
        daily_delay_cost_usd=project["daily_delay_cost_usd"],
    )

    assert res.baseline_handover_day == 124
    assert res.new_handover_day == 130
    assert res.net_slip_days == 6
    assert res.financial_exposure_usd == pytest.approx(1_080_000.0)
    assert res.recovery_cost_usd == pytest.approx(110_000.0)
    assert res.net_savings_usd == pytest.approx(790_000.0)
    assert res.unrecovered_days == 1
    assert res.recovery_options[0].resulting_handover_day == 125


def test_scenario_s4_cdu_float_absorption() -> None:
    """S4: MAT-CDU +12d -> Day 124 (+0d), $0 exposure, $0 expedite (float absorption)."""
    from app.cpm_engine import simulate_cascade
    from app.data_loader import load_project

    project = load_project("indus_dc1")
    res = simulate_cascade(
        project["activities"],
        project["materials"],
        material_id="MAT-CDU",
        extra_delay_days=12,
        daily_delay_cost_usd=project["daily_delay_cost_usd"],
    )

    assert res.baseline_handover_day == 124
    assert res.new_handover_day == 124
    assert res.net_slip_days == 0
    assert res.financial_exposure_usd == pytest.approx(0.0)
    assert res.recovery_cost_usd == pytest.approx(0.0)
    assert res.net_savings_usd == pytest.approx(0.0)
    assert res.unrecovered_days == 0


def test_risk_radar_top3_and_silent_killers() -> None:
    """Risk Radar top 3: MAT-UPS 5.33 (BP 3d), MAT-GEN 4.40 (BP 10d), MAT-BUSWAY 4.40 (BP 5d)."""
    from app.cpm_engine import compute_risk_radar
    from app.data_loader import load_project

    project = load_project("indus_dc1")
    items = compute_risk_radar(project["activities"], project["materials"], top_k=8)
    assert len(items) == 8

    # Top item must be MAT-UPS
    assert items[0].material_id == "MAT-UPS"
    assert items[0].breaking_point_days == 3
    assert items[0].risk_score == pytest.approx(5.33)
    assert items[0].silent_killer_flag is True

    # Top 3 must consist of MAT-UPS, MAT-GEN, MAT-BUSWAY
    top3 = {item.material_id: item for item in items[:3]}
    assert set(top3.keys()) == {"MAT-UPS", "MAT-GEN", "MAT-BUSWAY"}
    assert top3["MAT-GEN"].breaking_point_days == 10
    assert top3["MAT-GEN"].risk_score == pytest.approx(4.40)
    assert top3["MAT-GEN"].silent_killer_flag is True
    assert top3["MAT-BUSWAY"].breaking_point_days == 5
    assert top3["MAT-BUSWAY"].risk_score == pytest.approx(4.40)
    assert top3["MAT-BUSWAY"].silent_killer_flag is True

    for item in items:
        assert item.roj_day == item.eta_day + item.breaking_point_days - 1
        assert item.silent_killer_flag == (item.risk_score > 4.0)


def test_dag_rejects_cycles_and_self_loops(tmp_path: Path) -> None:
    """load_project_file must reject DAG cycles and self-loops with ValueError."""
    import json
    from app.data_loader import load_project_file

    cycle_payload = {
        "schema_version": "1.0",
        "project_id": "cycle_test",
        "daily_delay_cost_usd": 10000.0,
        "activities": {
            "A": {"name": "A", "dur": 5, "preds": ["B"], "mat": None},
            "B": {"name": "B", "dur": 5, "preds": ["A"], "mat": None},
        },
        "materials": {},
    }
    cycle_file = tmp_path / "cycle.json"
    cycle_file.write_text(json.dumps(cycle_payload), encoding="utf-8")
    with pytest.raises(ValueError):
        load_project_file(cycle_file)

    self_loop_payload = {
        "schema_version": "1.0",
        "project_id": "self_loop_test",
        "daily_delay_cost_usd": 10000.0,
        "activities": {
            "A": {"name": "A", "dur": 5, "preds": ["A"], "mat": None},
        },
        "materials": {},
    }
    self_file = tmp_path / "self_loop.json"
    self_file.write_text(json.dumps(self_loop_payload), encoding="utf-8")
    with pytest.raises(ValueError):
        load_project_file(self_file)


def test_dag_rejects_unknown_dependencies_materials_and_negative_duration(tmp_path: Path) -> None:
    """load_project_file must reject unknown pred IDs, unknown materials, and negative durations."""
    import json
    from app.data_loader import load_project_file

    bad_pred = {
        "project_id": "bad_pred",
        "activities": {"A": {"name": "A", "dur": 5, "preds": ["NOPE"], "mat": None}},
        "materials": {},
    }
    p1 = tmp_path / "bad_pred.json"
    p1.write_text(json.dumps(bad_pred), encoding="utf-8")
    with pytest.raises(ValueError):
        load_project_file(p1)

    bad_mat = {
        "project_id": "bad_mat",
        "activities": {"A": {"name": "A", "dur": 5, "preds": [], "mat": "MAT-NOPE"}},
        "materials": {},
    }
    p2 = tmp_path / "bad_mat.json"
    p2.write_text(json.dumps(bad_mat), encoding="utf-8")
    with pytest.raises(ValueError):
        load_project_file(p2)

    neg_dur = {
        "project_id": "neg_dur",
        "activities": {"A": {"name": "A", "dur": -3, "preds": [], "mat": None}},
        "materials": {},
    }
    p3 = tmp_path / "neg_dur.json"
    p3.write_text(json.dumps(neg_dur), encoding="utf-8")
    with pytest.raises(ValueError):
        load_project_file(p3)


def test_baseline_immutability_across_simulations() -> None:
    """Repeated simulate_cascade runs and caller mutations must not corrupt baseline state."""
    from app.cpm_engine import build_baseline_bars, simulate_cascade
    from app.data_loader import load_project

    project = load_project("indus_dc1")
    snapshot = copy.deepcopy(project)

    for mat_id, delay in [("MAT-MVSWG", 14), ("MAT-BUSWAY", 6), ("MAT-GEN", 15), ("MAT-CDU", 12)]:
        simulate_cascade(project["activities"], project["materials"], mat_id, delay)

    assert project == snapshot
    day, crit, _ = build_baseline_bars(project["activities"], project["materials"])
    assert day == 124
    assert crit == ["A01", "A03", "A07", "A08", "A10", "A11", "A12"]

    # Mutating returned project dict must not affect subsequent load_project calls
    project["materials"]["MAT-MVSWG"]["eta"] = 999
    fresh = load_project("indus_dc1")
    assert fresh["materials"]["MAT-MVSWG"]["eta"] == 50


def test_root_verify_fixtures_script_passes() -> None:
    """Root verify_fixtures.py must pass cleanly with stdlib-only verification."""
    proc = subprocess.run(
        [sys.executable, str(REPO_ROOT / "verify_fixtures.py")],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"verify_fixtures.py failed: {proc.stderr}\n{proc.stdout}"
    assert "Verified the baseline, 6 scenarios, and 8 material breakpoints." in proc.stdout
