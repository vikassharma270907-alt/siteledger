"""Recompute the handoff's synthetic schedule answers with Python stdlib only."""

import json
from functools import cache
from pathlib import Path


FIXTURES = Path(__file__).resolve().parent / "fixtures"


def load_json(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def calculate(project, ready_override):
    """Calculate milestone finish and its controlling activity set recursively."""
    activities = {row["id"]: row for row in project["activities"]}
    ready = project["materials"] | ready_override

    @cache
    def trace(activity_id):
        row = activities[activity_id]
        predecessor_results = [trace(predecessor) for predecessor in row["predecessors"]]
        gates = [ready[material] for material in row["materials"]]
        start = max([0, *gates, *(finish for finish, _ in predecessor_results)])
        controlling = {activity_id}
        for finish, upstream in predecessor_results:
            if finish == start:
                controlling.update(upstream)
        return start + row["duration"], controlling

    return trace(project["handover_id"])


def check(label, actual, expected):
    if actual != expected:
        raise ValueError(f"{label}: expected {expected!r}, got {actual!r}")


def verify():
    project = load_json("project.json")
    expected = load_json("schedule_expected.json")
    baseline, controlling = calculate(project, {})
    check("baseline day", baseline, expected["baseline_handover_day"])
    check("baseline controlling activities", controlling,
          set(expected["baseline_controlling_activity_ids"]))

    computed_scenarios = {}
    for scenario in project["scenarios"]:
        scenario_id = scenario["id"]
        handover, _ = calculate(project, scenario["overrides"])
        delay = max(0, handover - baseline)
        computed_scenarios[scenario_id] = {
            "id": scenario_id,
            "handover_day": handover,
            "delay_days": delay,
            "exposure_cents": delay * project["delay_cost_cents_per_day"],
            "option_cost_cents": scenario["incremental_cost_cents"],
            "net_avoided_cents": None,
        }
    for scenario in project["scenarios"]:
        if scenario["compare_to"] is None:
            continue
        option = computed_scenarios[scenario["id"]]
        comparison = computed_scenarios[scenario["compare_to"]]
        original_total = comparison["exposure_cents"] + comparison["option_cost_cents"]
        option_total = option["exposure_cents"] + option["option_cost_cents"]
        option["net_avoided_cents"] = original_total - option_total

    expected_scenarios = {row["id"]: row for row in expected["scenarios"]}
    check("scenario calculations", computed_scenarios, expected_scenarios)

    breakpoints = {}
    for material, ready_day in project["materials"].items():
        for day_shift in range(1, 366):
            finish, _ = calculate(project, {material: ready_day + day_shift})
            if finish > baseline:
                breakpoints[material] = day_shift
                break
    check("first handover-moving shifts", breakpoints, expected["first_handover_moving_shift_days"])
    print(f"Verified the baseline, {len(computed_scenarios)} scenarios, and {len(breakpoints)} material breakpoints.")


if __name__ == "__main__":
    verify()
