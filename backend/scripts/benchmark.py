"""Benchmark SiteLedger Offline Deterministic and optional Hybrid Gemini modes.

Runs 5 real timed iterations in Offline Deterministic Mode (mode="offline") across:
  - FIX-02, FIX-03, FIX-04, FIX-10 (gate photos)
  - FIX-09 (site-walk audio)
  - simulate_delay_cascade("MAT-MVSWG", 14)

If GEMINI_API_KEY is set in the environment, also runs 2 real timed Hybrid mode
calls on FIX-02 (catching API/rate-limit errors cleanly and reporting actual
fallback status without ever fabricating timings).

Uses an isolated temporary SQLite DB and LangGraph checkpoint DB directory so
backend/data/siteledger.db remains untouched.
"""

from __future__ import annotations

import json
import os
import statistics
import sys
import tempfile
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


@dataclass
class CaseMetrics:
    case_id: str
    kind: str
    mode: str
    iterations: int
    verdict_or_result: str
    mode_used_values: list[str]
    latencies_ms: list[float]
    mean_ms: float
    p50_ms: float
    p95_ms: float
    estimated_cost_usd_per_run: float
    total_cost_usd: float
    notes: str = ""


def _percentile_linear(values: list[float], pct: float) -> float:
    """Compute linear-interpolated percentile on a non-empty list of floats."""
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return round(ordered[0], 2)
    pos = (pct / 100.0) * (len(ordered) - 1)
    lo = int(pos)
    hi = min(lo + 1, len(ordered) - 1)
    frac = pos - lo
    val = ordered[lo] + frac * (ordered[hi] - ordered[lo])
    return round(val, 2)


def _time_case(
    *,
    case_id: str,
    kind: str,
    mode: str,
    iterations: int,
    fn: Callable[[], tuple[str, str, float]],
) -> CaseMetrics:
    latencies: list[float] = []
    costs: list[float] = []
    modes_used: list[str] = []
    last_verdict = ""

    for _ in range(iterations):
        t0 = time.perf_counter()
        verdict_label, mode_used, cost_usd = fn()
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        latencies.append(elapsed_ms)
        costs.append(float(cost_usd))
        modes_used.append(mode_used)
        last_verdict = verdict_label

    mean_ms = round(statistics.mean(latencies), 2)
    p50_ms = round(statistics.median(latencies), 2)
    p95_ms = _percentile_linear(latencies, 95.0)
    per_run_cost = round(statistics.mean(costs), 6)
    total_cost = round(sum(costs), 6)

    return CaseMetrics(
        case_id=case_id,
        kind=kind,
        mode=mode,
        iterations=iterations,
        verdict_or_result=last_verdict,
        mode_used_values=sorted(set(modes_used)),
        latencies_ms=latencies,
        mean_ms=mean_ms,
        p50_ms=p50_ms,
        p95_ms=p95_ms,
        estimated_cost_usd_per_run=per_run_cost,
        total_cost_usd=total_cost,
    )


def run_benchmark() -> dict[str, Any]:
    """Execute isolated SiteLedger benchmark suite and return structured metrics."""
    prev_db = os.environ.get("SITELEDGER_DB_PATH")
    prev_ckpt = os.environ.get("SITELEDGER_CHECKPOINT_DB")
    prev_approver = os.environ.get("SITELEDGER_APPROVER_ID")
    prev_temp = os.environ.get("SITELEDGER_TEMP_DIR")

    with tempfile.TemporaryDirectory(prefix="siteledger_bench_") as tmp_dir:
        tmp_path = Path(tmp_dir)
        os.environ["SITELEDGER_DB_PATH"] = str(tmp_path / "bench_siteledger.db")
        os.environ["SITELEDGER_CHECKPOINT_DB"] = str(tmp_path / "bench_checkpoints.db")
        os.environ["SITELEDGER_APPROVER_ID"] = "SUPT-INDUS-01"
        # Redacted images and uploads also stay out of backend/data.
        os.environ["SITELEDGER_TEMP_DIR"] = str(tmp_path / "media")

        try:
            from app import audit_db, workflow

            audit_db.init_db()

            offline_cases: list[CaseMetrics] = []

            photo_specs = [
                ("FIX-02", "Bay A"),
                ("FIX-03", "Bay B"),
                ("FIX-04", "Bay A"),
                ("FIX-10", "Bay A"),
            ]
            for fixture_id, bay in photo_specs:
                def _run_photo(fid: str = fixture_id, b: str = bay) -> tuple[str, str, float]:
                    res = workflow.run_verify_photo(
                        artifact_id=fid,
                        receiving_bay=b,
                        mode="offline",
                        project_id="indus_dc1",
                    )
                    return f"{res.verdict} (conf={res.confidence:.3f})", res.mode_used, res.estimated_cost_usd

                offline_cases.append(
                    _time_case(
                        case_id=fixture_id,
                        kind="gate_photo",
                        mode="offline",
                        iterations=5,
                        fn=_run_photo,
                    )
                )

            def _run_audio() -> tuple[str, str, float]:
                res = workflow.run_verify_audio(
                    artifact_id="FIX-09",
                    zone_id="Zone-GenYard",
                    synthetic_speaker_role="ROLE-SUPT-01",
                    mode="offline",
                    project_id="indus_dc1",
                )
                return f"REVIEW (conf={res.confidence:.3f}, decisions={len(res.decisions)})", res.mode_used, res.estimated_cost_usd

            offline_cases.append(
                _time_case(
                    case_id="FIX-09",
                    kind="sitewalk_audio",
                    mode="offline",
                    iterations=5,
                    fn=_run_audio,
                )
            )

            def _run_cascade() -> tuple[str, str, float]:
                res = workflow.run_simulate_cascade(
                    material_id="MAT-MVSWG",
                    extra_delay_days=14,
                    daily_delay_cost_usd=180000.0,
                    project_id="indus_dc1",
                )
                return f"handover={res.new_handover_day}d (net_savings=${res.net_savings_usd:,.0f})", "deterministic", 0.0

            offline_cases.append(
                _time_case(
                    case_id="MAT-MVSWG (+14d)",
                    kind="cpm_cascade",
                    mode="offline",
                    iterations=5,
                    fn=_run_cascade,
                )
            )

            all_offline_latencies = [ms for c in offline_cases for ms in c.latencies_ms]
            offline_aggregate = {
                "total_runs": len(all_offline_latencies),
                "mean_ms": round(statistics.mean(all_offline_latencies), 2),
                "p50_ms": round(statistics.median(all_offline_latencies), 2),
                "p95_ms": _percentile_linear(all_offline_latencies, 95.0),
                "estimated_cost_usd_per_run": 0.0,
            }

            gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
            hybrid_report: dict[str, Any]
            if not gemini_key:
                hybrid_report = {
                    "status": "skipped",
                    "reason": "GEMINI_API_KEY is not set in environment; hybrid mode not executed.",
                    "gemini_model": os.environ.get("GEMINI_MODEL", "gemini-3.8-flash"),
                    "runs": [],
                }
            else:
                hybrid_latencies: list[float] = []
                hybrid_costs: list[float] = []
                hybrid_runs: list[dict[str, Any]] = []
                for idx in range(2):
                    t0 = time.perf_counter()
                    try:
                        h_res = workflow.run_verify_photo(
                            artifact_id="FIX-02",
                            receiving_bay="Bay A",
                            mode="hybrid",
                            project_id="indus_dc1",
                        )
                        elapsed = round((time.perf_counter() - t0) * 1000.0, 2)
                        hybrid_latencies.append(elapsed)
                        hybrid_costs.append(float(h_res.estimated_cost_usd))
                        hybrid_runs.append(
                            {
                                "iteration": idx + 1,
                                "status": "ok" if h_res.mode_used == "hybrid" else h_res.mode_used,
                                "verdict": h_res.verdict,
                                "confidence": h_res.confidence,
                                "mode_used": h_res.mode_used,
                                "latency_ms": elapsed,
                                "estimated_cost_usd": float(h_res.estimated_cost_usd),
                            }
                        )
                    except Exception as exc:
                        elapsed = round((time.perf_counter() - t0) * 1000.0, 2)
                        hybrid_latencies.append(elapsed)
                        hybrid_costs.append(0.0)
                        hybrid_runs.append(
                            {
                                "iteration": idx + 1,
                                "status": "error",
                                "error": str(exc),
                                "latency_ms": elapsed,
                                "estimated_cost_usd": 0.0,
                            }
                        )

                hybrid_report = {
                    "status": "executed",
                    "gemini_model": os.environ.get("GEMINI_MODEL", "gemini-3.8-flash"),
                    "iterations": len(hybrid_runs),
                    "mean_ms": round(statistics.mean(hybrid_latencies), 2),
                    "p50_ms": round(statistics.median(hybrid_latencies), 2),
                    "p95_ms": _percentile_linear(hybrid_latencies, 95.0),
                    "estimated_cost_usd_per_run": round(statistics.mean(hybrid_costs), 6),
                    "runs": hybrid_runs,
                }

            return {
                "schema_version": "1.0",
                "isolated_db_dir": str(tmp_path),
                "offline_cases": [asdict(c) for c in offline_cases],
                "offline_aggregate": offline_aggregate,
                "hybrid": hybrid_report,
            }
        finally:
            if prev_db is None:
                os.environ.pop("SITELEDGER_DB_PATH", None)
            else:
                os.environ["SITELEDGER_DB_PATH"] = prev_db
            if prev_ckpt is None:
                os.environ.pop("SITELEDGER_CHECKPOINT_DB", None)
            else:
                os.environ["SITELEDGER_CHECKPOINT_DB"] = prev_ckpt
            if prev_approver is None:
                os.environ.pop("SITELEDGER_APPROVER_ID", None)
            else:
                os.environ["SITELEDGER_APPROVER_ID"] = prev_approver
            if prev_temp is None:
                os.environ.pop("SITELEDGER_TEMP_DIR", None)
            else:
                os.environ["SITELEDGER_TEMP_DIR"] = prev_temp


def _print_summary(report: dict[str, Any]) -> None:
    print("=" * 96)
    print("SiteLedger Benchmark — Offline Deterministic Mode (5 iterations/case, isolated temp DB)")
    print("=" * 96)
    header = (
        f"{'Case':<20} {'Kind':<15} {'Mean (ms)':>10} {'p50 (ms)':>10} "
        f"{'p95 (ms)':>10} {'Cost/Run ($)':>13}  {'Observed Result'}"
    )
    print(header)
    print("-" * 96)
    for c in report["offline_cases"]:
        print(
            f"{c['case_id']:<20} {c['kind']:<15} {c['mean_ms']:>10.2f} {c['p50_ms']:>10.2f} "
            f"{c['p95_ms']:>10.2f} {c['estimated_cost_usd_per_run']:>13.6f}  {c['verdict_or_result']}"
        )
    agg = report["offline_aggregate"]
    print("-" * 96)
    print(
        f"{'ALL OFFLINE (n=' + str(agg['total_runs']) + ')':<36} "
        f"{agg['mean_ms']:>10.2f} {agg['p50_ms']:>10.2f} {agg['p95_ms']:>10.2f} "
        f"{agg['estimated_cost_usd_per_run']:>13.6f}"
    )
    print()
    print("Hybrid Mode (FIX-02):")
    hyb = report["hybrid"]
    if hyb["status"] != "executed":
        print(f"  Status: {hyb['status']} — {hyb['reason']}")
    else:
        print(
            f"  Model: {hyb['gemini_model']} | Mean: {hyb['mean_ms']:.2f} ms | "
            f"p50: {hyb['p50_ms']:.2f} ms | p95: {hyb['p95_ms']:.2f} ms | "
            f"Cost/Run: ${hyb['estimated_cost_usd_per_run']:.6f}"
        )
        for r in hyb["runs"]:
            print(f"  Run {r['iteration']}: {r}")
    print()
    print("JSON Metrics:")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    metrics = run_benchmark()
    _print_summary(metrics)
