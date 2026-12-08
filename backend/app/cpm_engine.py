"""Deterministic CPM solver, delay cascade simulator, and Breaking-Point Risk Radar."""

from __future__ import annotations

from app.data_loader import validate_project_dag
from app.models import ActivityBar, CascadeResult, RecoveryOption, RiskRadarItem


def _base_material_etas(materials: dict) -> dict[str, int]:
    """Extract baseline integer ETAs without mutating input material dicts."""
    return {mid: int(mat.get("eta", 0)) for mid, mat in materials.items()}


def _build_topo_and_succs(activities: dict) -> tuple[list[str], dict[str, list[str]]]:
    """Validate DAG via Kahn's sort and build successor adjacency list."""
    topo_order = validate_project_dag({"activities": activities, "materials": _extract_used_materials(activities)})
    succs: dict[str, list[str]] = {aid: [] for aid in activities}
    for aid, act in activities.items():
        for pred in act.get("preds", []):
            if aid not in succs[pred]:
                succs[pred].append(aid)
    return topo_order, succs


def _extract_used_materials(activities: dict) -> dict[str, dict]:
    """Build minimal material key map for DAG validation inside solve_cpm."""
    return {act["mat"]: {} for act in activities.values() if act.get("mat") is not None}


def solve_cpm(
    activities: dict,
    mat_etas: dict[str, int],
) -> tuple[int, dict[str, int], dict[str, int], dict[str, int], dict[str, int], dict[str, int], list[str]]:
    """Compute forward/backward CPM passes with material release constraints.

    Returns `(handover, es, ef, ls, lf, tf, crit_path)`.
    """
    topo_order, succs = _build_topo_and_succs(activities)

    es: dict[str, int] = {}
    ef: dict[str, int] = {}
    for aid in topo_order:
        act = activities[aid]
        pred_ef = max((ef[p] for p in act.get("preds", [])), default=0)
        mat_id = act.get("mat")
        mat_eta = int(mat_etas.get(mat_id, 0)) if mat_id else 0
        es[aid] = max(pred_ef, mat_eta)
        ef[aid] = es[aid] + int(act["dur"])

    handover = max(ef.values(), default=0)

    ls: dict[str, int] = {}
    lf: dict[str, int] = {}
    tf: dict[str, int] = {}
    for aid in reversed(topo_order):
        lf[aid] = min((ls[s] for s in succs[aid]), default=handover)
        ls[aid] = lf[aid] - int(activities[aid]["dur"])
        tf[aid] = ls[aid] - es[aid]

    crit_path = [aid for aid in topo_order if tf[aid] == 0]
    return handover, es, ef, ls, lf, tf, crit_path


def _to_activity_bars(
    topo_order: list[str],
    activities: dict,
    base_metrics: tuple[dict[str, int], dict[str, int], dict[str, int], dict[str, int], dict[str, int]],
    new_metrics: tuple[dict[str, int], dict[str, int], dict[str, int], dict[str, int], dict[str, int]],
) -> list[ActivityBar]:
    """Construct ActivityBar models comparing baseline and scenario CPM passes."""
    b_es, b_ef, b_ls, b_lf, b_tf = base_metrics
    n_es, n_ef, n_ls, n_lf, n_tf = new_metrics
    bars: list[ActivityBar] = []
    for aid in topo_order:
        act = activities[aid]
        bars.append(
            ActivityBar(
                activity_id=aid,
                name=str(act.get("name", aid)),
                dur=int(act["dur"]),
                preds=list(act.get("preds", [])),
                mat=act.get("mat"),
                base_es=b_es[aid],
                base_ef=b_ef[aid],
                base_ls=b_ls[aid],
                base_lf=b_lf[aid],
                base_tf=b_tf[aid],
                new_es=n_es[aid],
                new_ef=n_ef[aid],
                new_ls=n_ls[aid],
                new_lf=n_lf[aid],
                new_tf=n_tf[aid],
                slip_days=n_ef[aid] - b_ef[aid],
                is_critical=(n_tf[aid] == 0),
                is_baseline_critical=(b_tf[aid] == 0),
            )
        )
    return bars


def build_baseline_bars(
    activities: dict,
    materials: dict,
) -> tuple[int, list[str], list[ActivityBar]]:
    """Compute baseline CPM handover, critical path, and ActivityBar list."""
    topo_order = validate_project_dag({"activities": activities, "materials": materials})
    base_etas = _base_material_etas(materials)
    handover, es, ef, ls, lf, tf, crit_path = solve_cpm(activities, base_etas)
    metrics = (es, ef, ls, lf, tf)
    bars = _to_activity_bars(topo_order, activities, metrics, metrics)
    return handover, crit_path, bars


def _compute_recovery_options(
    activities: dict,
    materials: dict,
    delayed_etas: dict[str, int],
    baseline_handover: int,
    new_handover: int,
    daily_delay_cost_usd: float,
) -> list[RecoveryOption]:
    """Evaluate bounded deterministic expediting options sorted by net savings descending."""
    if new_handover <= baseline_handover:
        return []

    options: list[RecoveryOption] = []
    for mid, mat in materials.items():
        max_recover = int(mat.get("max_recover_days", 0))
        cost_per_day = float(mat.get("expedite_cost_per_day", 0.0))
        if max_recover <= 0:
            continue

        best_opt: RecoveryOption | None = None
        current_eta = delayed_etas[mid]
        for recover_days in range(1, max_recover + 1):
            candidate_etas = dict(delayed_etas)
            candidate_etas[mid] = max(0, current_eta - recover_days)
            res_handover, *_ = solve_cpm(activities, candidate_etas)
            if res_handover >= new_handover:
                continue

            avoided_days = new_handover - max(baseline_handover, res_handover)
            if avoided_days <= 0:
                continue

            recovery_cost = round(recover_days * cost_per_day, 2)
            avoided_exposure = round(avoided_days * daily_delay_cost_usd, 2)
            net_savings = round(avoided_exposure - recovery_cost, 2)
            unrecovered = max(0, res_handover - baseline_handover)

            candidate = RecoveryOption(
                material_id=mid,
                action=f"Expedite {mid} ({mat.get('part_tag', mid)}) by {recover_days}d",
                recover_days=recover_days,
                recovery_cost_usd=recovery_cost,
                avoided_exposure_usd=avoided_exposure,
                net_savings_usd=net_savings,
                resulting_handover_day=res_handover,
                unrecovered_days=unrecovered,
            )
            if best_opt is None or candidate.net_savings_usd > best_opt.net_savings_usd:
                best_opt = candidate

        if best_opt is not None:
            options.append(best_opt)

    options.sort(key=lambda opt: (-opt.net_savings_usd, opt.recovery_cost_usd, opt.material_id))
    return options


def simulate_cascade(
    activities: dict,
    materials: dict,
    material_id: str,
    extra_delay_days: int,
    daily_delay_cost_usd: float = 180_000.0,
    assumption_source: str = "Synthetic demo assumption: $180,000/day",
) -> CascadeResult:
    """Simulate a material delay cascade and deterministic expedite recovery economics."""
    topo_order = validate_project_dag({"activities": activities, "materials": materials})
    if material_id not in materials:
        raise ValueError(f"Unknown material_id: {material_id!r}")
    if isinstance(extra_delay_days, bool) or not isinstance(extra_delay_days, int) or extra_delay_days < 0:
        raise ValueError(f"extra_delay_days must be a non-negative integer, got {extra_delay_days!r}")

    base_etas = _base_material_etas(materials)
    baseline_handover, b_es, b_ef, b_ls, b_lf, b_tf, _ = solve_cpm(activities, base_etas)

    delayed_etas = dict(base_etas)
    delayed_etas[material_id] = base_etas[material_id] + extra_delay_days
    new_handover, n_es, n_ef, n_ls, n_lf, n_tf, new_crit_path = solve_cpm(activities, delayed_etas)

    net_slip = max(0, new_handover - baseline_handover)
    financial_exposure = round(net_slip * daily_delay_cost_usd, 2)

    slipped_activities = {
        aid: n_ef[aid] - b_ef[aid]
        for aid in topo_order
        if n_ef[aid] > b_ef[aid]
    }
    bars = _to_activity_bars(
        topo_order,
        activities,
        (b_es, b_ef, b_ls, b_lf, b_tf),
        (n_es, n_ef, n_ls, n_lf, n_tf),
    )

    recovery_options = _compute_recovery_options(
        activities=activities,
        materials=materials,
        delayed_etas=delayed_etas,
        baseline_handover=baseline_handover,
        new_handover=new_handover,
        daily_delay_cost_usd=daily_delay_cost_usd,
    )

    if net_slip == 0:
        best_summary = "No handover slip: project float absorbed the material delay ($0 expedite)."
        rec_cost = 0.0
        net_savings = 0.0
        unrecovered = 0
    elif recovery_options:
        best = recovery_options[0]
        rec_cost = best.recovery_cost_usd
        net_savings = best.net_savings_usd
        unrecovered = best.unrecovered_days
        best_summary = (
            f"{best.action} for ${rec_cost:,.0f} -> saves ${net_savings:,.0f} net "
            f"(handover Day {best.resulting_handover_day}, {unrecovered}d unrecovered)"
        )
    else:
        rec_cost = 0.0
        net_savings = 0.0
        unrecovered = net_slip
        best_summary = f"No viable expedite recovery available; {net_slip}d unrecovered slip."

    return CascadeResult(
        material_id=material_id,
        extra_delay_days=extra_delay_days,
        baseline_handover_day=baseline_handover,
        new_handover_day=new_handover,
        net_slip_days=net_slip,
        financial_exposure_usd=financial_exposure,
        assumption_source=assumption_source,
        slipped_activities=slipped_activities,
        new_critical_path=new_crit_path,
        best_recovery_summary=best_summary,
        recovery_cost_usd=rec_cost,
        net_savings_usd=net_savings,
        unrecovered_days=unrecovered,
        activity_bars=bars,
        recovery_options=recovery_options,
    )


def compute_risk_radar(
    activities: dict,
    materials: dict,
    top_k: int = 8,
) -> list[RiskRadarItem]:
    """Rank materials by Breaking-Point Risk Score using binary search over 1..365 days."""
    topo_order = validate_project_dag({"activities": activities, "materials": materials})
    base_etas = _base_material_etas(materials)
    baseline_handover, _, _, ls, _, _, _ = solve_cpm(activities, base_etas)

    mat_to_activity: dict[str, str] = {}
    for aid in topo_order:
        mid = activities[aid].get("mat")
        if mid is not None:
            if mid not in mat_to_activity or ls[aid] < ls[mat_to_activity[mid]]:
                mat_to_activity[mid] = aid

    items: list[RiskRadarItem] = []
    for mid, mat in materials.items():
        if mid not in mat_to_activity:
            continue

        lo, hi = 1, 365
        bp: int | None = None
        while lo <= hi:
            mid_shift = (lo + hi) // 2
            shifted_etas = dict(base_etas)
            shifted_etas[mid] = base_etas[mid] + mid_shift
            shifted_handover, *_ = solve_cpm(activities, shifted_etas)
            if shifted_handover > baseline_handover:
                bp = mid_shift
                hi = mid_shift - 1
            else:
                lo = mid_shift + 1

        if bp is None:
            continue

        eta_day = base_etas[mid]
        roj_day = eta_day + bp - 1
        confidence = float(mat.get("confidence", 0.5))
        risk_score = round((1.0 - confidence) * (100.0 / bp), 2)

        items.append(
            RiskRadarItem(
                material_id=mid,
                material_name=str(mat.get("csi_title", mat.get("name", mid))),
                po_id=str(mat.get("po_id", "")),
                csi_section=str(mat.get("csi_section", "")),
                activity_id=mat_to_activity[mid],
                eta_day=eta_day,
                roj_day=roj_day,
                breaking_point_days=bp,
                confidence=confidence,
                risk_score=risk_score,
                silent_killer_flag=(risk_score > 4.0),
            )
        )

    items.sort(key=lambda item: (-item.risk_score, item.confidence, item.breaking_point_days, item.material_id))
    return items[: max(0, top_k)]
