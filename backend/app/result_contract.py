"""Stage-0 Result contract engine for the DEMO-DC7 snapshot.

Emits envelopes shaped by ``contracts/result.schema.json`` (JSON Schema Draft 2020-12) for:

* ``verify_delivery``: exact PO-line receiving rules over annotated label candidates from
  ``fixtures/delivery_cases.json`` (F01..F08), and
* ``simulate_schedule_impact``: the six dated scenarios in ``fixtures/project.json``, using the same
  CPM solver as the operational API.

The operational REST/MCP API (``indus_dc1``) keeps its own models in ``app/models.py``. This module
is the conformance surface for the published contract and its labeled cases. It makes no model calls,
reads no annotation fields (``expected``, ``description``), and never anchors a source to a field
that was not observed.

Confidence uses the project formula ``clip(w_tier*(0.4+0.6*a_cross)*(0.5+0.5*c_fields), 0, 0.99)``:

* ``w_tier`` is the offline OCR tier when the PO line resolves in the snapshot, otherwise the
  unconfirmed tier, because no project record corroborates an unresolved identity;
* ``a_cross`` is the weakest per-field agreement, ``1 / distinct values`` across the label candidates
  and, for revision, the linked shipment record;
* ``c_fields`` is the share of required label fields with at least one candidate.

Run ``uv run python -m app.result_contract`` from ``backend/`` for a validated summary of all cases.
"""

from __future__ import annotations

from typing import Any

from app.cpm_engine import solve_cpm
from app.verifier import CONFIDENCE_HUMAN_GATE_THRESHOLD, TIER_WEIGHTS, compute_calibrated_confidence

REQUIRED_FIELDS = ("po_id", "line", "asset_id", "model", "revision", "declared_qty", "bay")
IDENTITY_FIELDS = ("po_id", "line")
# Fields compared as case-insensitive identifiers. `line` stays an exact string so "010" != "10".
_UPPERCASE_FIELDS = {"po_id", "asset_id", "model", "revision", "bay"}

CASES_DOCUMENT = "delivery_cases.json"
CASES_VERSION = "synthetic-v1"
PROJECT_DOCUMENT = "project.json"
# Annotated candidates stand in for the offline OCR extractor's output.
LABEL_SOURCE_TIER = "offline_ocr"

_NEXT_ACTIONS = {
    "MATCH": (
        "Administrative evidence check passed. Formal receiving, installation and safety clearance "
        "remain with the project team."
    ),
    "HOLD": (
        "Hold for receiving review. Ask the submittal owner to confirm the shipment and procurement to "
        "request a dated replacement or release option."
    ),
    "REVIEW": (
        "Route to receiving review. Confirm the label with a second photo, a manual lot count or the "
        "shipment documents before any decision."
    ),
    "UNMATCHED": (
        "Quarantine pending identification. The PO line is not in the active snapshot; ask procurement "
        "to confirm the order reference."
    ),
}


def _pointer(*parts: object) -> str:
    """Build an RFC 6901 JSON Pointer from path parts."""
    escaped = [str(p).replace("~", "~0").replace("/", "~1") for p in parts]
    return "/" + "/".join(escaped)


def _normalize(field: str, value: Any) -> Any:
    if field == "declared_qty":
        if isinstance(value, bool):
            return None
        if isinstance(value, int):
            return value
        text = str(value).strip()
        return int(text) if text.isdigit() else None
    text = str(value).strip()
    return text.upper() if field in _UPPERCASE_FIELDS else text


def _distinct(values: list[Any]) -> list[Any]:
    return list(dict.fromkeys(values))


def _require_one(rows: list[tuple[int, dict]], what: str) -> tuple[int, dict] | None:
    if len(rows) > 1:
        raise ValueError(f"Invalid snapshot: {len(rows)} rows for {what}; expected at most one")
    return rows[0] if rows else None


class _Sources:
    """Ordered, de-duplicated source records for one envelope."""

    def __init__(self) -> None:
        self._items: dict[str, dict] = {}

    def add(self, source_id: str, kind: str, document_id: str, version: str, pointer: str, text: str) -> str:
        if source_id not in self._items:
            self._items[source_id] = {
                "id": source_id,
                "kind": kind,
                "document_id": document_id,
                "document_version": version,
                "locator": {"json_pointer": pointer},
                "text": text,
            }
        return source_id

    def as_list(self) -> list[dict]:
        return list(self._items.values())


def _finding(field: str, reason_code: str, observed: Any, required: Any, source_ids: list[str]) -> dict:
    return {
        "field": field,
        "reason_code": reason_code,
        "observed": observed,
        "required": required,
        "source_ids": _distinct(source_ids),
    }


def verify_delivery_case(snapshot: dict, case: dict, *, case_index: int) -> dict:
    """Evaluate one annotated delivery case and return a ``verify_delivery`` envelope."""
    snapshot_id = str(snapshot["snapshot_id"])
    case_id = str(case["id"])
    sources = _Sources()

    raw_candidates: dict[str, list[Any]] = case.get("candidates") or {}
    values: dict[str, list[Any]] = {}
    label_ids: dict[str, str] = {}
    for field in REQUIRED_FIELDS:
        raw = list(raw_candidates.get(field) or [])
        if not raw:
            continue
        values[field] = _distinct([_normalize(field, v) for v in raw])
        label_ids[field] = sources.add(
            f"label-{field.replace('_', '-')}",
            "operator_input",
            CASES_DOCUMENT,
            CASES_VERSION,
            _pointer("cases", case_index, "candidates", field),
            f"Annotated label candidate {field}: {', '.join(str(v) for v in raw)}",
        )

    def absence_source() -> str:
        # Points at the candidates object itself: it shows which fields were read, never a missing one.
        present = ", ".join(values) or "none"
        return sources.add(
            "label-candidates",
            "operator_input",
            CASES_DOCUMENT,
            CASES_VERSION,
            _pointer("cases", case_index, "candidates"),
            f"Annotated label candidates present: {present}",
        )

    observed_bay_raw = case.get("observed_bay")
    operator_bay_id: str | None = None
    if observed_bay_raw is not None and str(observed_bay_raw).strip():
        operator_bay_id = sources.add(
            "operator-bay",
            "operator_input",
            CASES_DOCUMENT,
            CASES_VERSION,
            _pointer("cases", case_index, "observed_bay"),
            str(observed_bay_raw),
        )

    review: list[dict] = []
    hold: list[dict] = []
    po_row: dict | None = None
    po_ref = ""
    unmatched_finding: dict | None = None
    revision_observations: list[Any] = list(values.get("revision", []))
    # Report the identity as read whenever it is unambiguous, resolved or not.
    po_id_out: str | None = values["po_id"][0] if len(values.get("po_id", [])) == 1 else None
    line_out: str | None = values["line"][0] if len(values.get("line", [])) == 1 else None

    # 1. Identity: exact PO number and line identifier.
    identity_ok = True
    for field in IDENTITY_FIELDS:
        if field not in values:
            review.append(_finding(field, "MISSING_IDENTITY", None, None, [absence_source()]))
            identity_ok = False
        elif len(values[field]) > 1:
            observed = ", ".join(str(v) for v in values[field])
            review.append(_finding(field, "CONFLICTING_EVIDENCE", observed, None, [label_ids[field]]))
            identity_ok = False

    if identity_ok:
        found = _require_one(
            [
                (j, row)
                for j, row in enumerate(snapshot.get("purchase_order_lines", []))
                if _normalize("po_id", row["po_id"]) == po_id_out and str(row["line"]).strip() == line_out
            ],
            f"PO {po_id_out} line {line_out}",
        )
        if found is None:
            lines_id = sources.add(
                "snapshot-po-lines",
                "project_record",
                PROJECT_DOCUMENT,
                snapshot_id,
                _pointer("purchase_order_lines"),
                f"No PO line {po_id_out} line {line_out} in snapshot {snapshot_id}",
            )
            unmatched_finding = _finding(
                "po_line",
                "PO_LINE_NOT_IN_SNAPSHOT",
                f"{po_id_out} line {line_out}",
                None,
                [label_ids["po_id"], label_ids["line"], lines_id],
            )
        else:
            j, po_row = found
            po_ref = sources.add(
                "po-record",
                "project_record",
                PROJECT_DOCUMENT,
                snapshot_id,
                _pointer("purchase_order_lines", j),
                (
                    f"{po_row['po_id']} line {po_row['line']}, {po_row['model']}, "
                    f"expected lot quantity {po_row['expected_lot_qty']}, Bay {po_row['bay']}"
                ),
            )

    if po_row is not None:
        as_of_day = int(snapshot["as_of_day"])

        # 2. Approval effective for this exact order line on the snapshot day.
        approval = _require_one(
            [
                (k, row)
                for k, row in enumerate(snapshot.get("approvals", []))
                if row["id"] == po_row.get("approval_id")
                and row["po_id"] == po_row["po_id"]
                and str(row["line"]) == str(po_row["line"])
            ],
            f"approval {po_row.get('approval_id')}",
        )
        approval_ref: str | None = None
        approved_revision: str | None = None
        if approval is not None:
            k, approval_row = approval
            approval_ref = sources.add(
                "approval-record",
                "project_record",
                PROJECT_DOCUMENT,
                snapshot_id,
                _pointer("approvals", k),
                (
                    f"{approval_row['id']} approved revision {approval_row['approved_revision']}, "
                    f"effective Day {approval_row['effective_day']}"
                ),
            )
            if int(approval_row["effective_day"]) <= as_of_day:
                approved_revision = _normalize("revision", approval_row["approved_revision"])
        if approved_revision is None:
            printed = values.get("revision", [None])[0] if len(values.get("revision", [])) == 1 else None
            review.append(
                _finding(
                    "revision",
                    "NO_EFFECTIVE_APPROVAL",
                    printed,
                    None,
                    [ref for ref in (label_ids.get("revision"), po_ref, approval_ref) if ref],
                )
            )

        # 3. Shipment asset record that links the observed asset to this order line.
        shipment_ref: str | None = None
        declared_revision: str | None = None
        if "asset_id" not in values:
            review.append(_finding("asset_id", "MISSING_REQUIRED_FIELD", None, None, [absence_source(), po_ref]))
        elif len(values["asset_id"]) > 1:
            observed = ", ".join(values["asset_id"])
            review.append(_finding("asset_id", "CONFLICTING_EVIDENCE", observed, None, [label_ids["asset_id"]]))
        else:
            asset_id = values["asset_id"][0]
            asset = _require_one(
                [
                    (m, row)
                    for m, row in enumerate(snapshot.get("shipment_assets", []))
                    if _normalize("asset_id", row["asset_id"]) == asset_id
                ],
                f"shipment asset {asset_id}",
            )
            if asset is None:
                review.append(_finding("asset_id", "ASSET_RECORD_NOT_FOUND", asset_id, None, [label_ids["asset_id"], po_ref]))
            else:
                m, asset_row = asset
                shipment_ref = sources.add(
                    "shipment-record",
                    "project_record",
                    PROJECT_DOCUMENT,
                    snapshot_id,
                    _pointer("shipment_assets", m),
                    (
                        f"{asset_row['asset_id']} linked to {asset_row['po_id']} line {asset_row['line']}, "
                        f"declared revision {asset_row['declared_revision']}"
                    ),
                )
                linked = asset_row["po_id"] == po_row["po_id"] and str(asset_row["line"]) == str(po_row["line"])
                if not linked:
                    review.append(
                        _finding(
                            "asset_id",
                            "ASSET_NOT_LINKED_TO_LINE",
                            asset_id,
                            None,
                            [label_ids["asset_id"], shipment_ref, po_ref],
                        )
                    )
                    shipment_ref = None
                else:
                    declared_revision = _normalize("revision", asset_row["declared_revision"])
                    revision_observations = _distinct(revision_observations + [declared_revision])

        # 4. Field-by-field comparison against the resolved line and its records.
        def compare(field: str, required: Any, reason: str, refs: list[str | None]) -> None:
            present = values.get(field)
            refs_clean = [r for r in refs if r]
            if not present:
                review.append(_finding(field, "MISSING_REQUIRED_FIELD", None, required, [absence_source(), *refs_clean]))
            elif len(present) > 1 or present[0] is None:
                observed = ", ".join(str(v) for v in present)
                review.append(_finding(field, "CONFLICTING_EVIDENCE", observed, required, [label_ids[field], *refs_clean]))
            elif present[0] != required:
                hold.append(_finding(field, reason, present[0], required, [label_ids[field], *refs_clean]))

        compare("model", _normalize("model", po_row["model"]), "MODEL_MISMATCH", [po_ref])

        if "revision" not in values:
            review.append(_finding("revision", "MISSING_REQUIRED_FIELD", None, approved_revision, [absence_source()]))
        elif len(values["revision"]) > 1:
            observed = ", ".join(values["revision"])
            review.append(_finding("revision", "CONFLICTING_EVIDENCE", observed, approved_revision, [label_ids["revision"]]))
        elif shipment_ref is not None and declared_revision is not None:
            printed = values["revision"][0]
            if printed != declared_revision:
                # Label and linked record disagree: conflicting evidence, not a verified discrepancy.
                review.append(
                    _finding(
                        "revision",
                        "SHIPMENT_RECORD_CONFLICT",
                        printed,
                        declared_revision,
                        [label_ids["revision"], shipment_ref],
                    )
                )
            elif approved_revision is not None and printed != approved_revision:
                hold.append(
                    _finding(
                        "revision",
                        "REVISION_MISMATCH",
                        printed,
                        approved_revision,
                        [label_ids["revision"], shipment_ref, approval_ref],
                    )
                )

        compare("declared_qty", int(po_row["expected_lot_qty"]), "DECLARED_QUANTITY_MISMATCH", [po_ref])
        compare("bay", _normalize("bay", po_row["bay"]), "PRINTED_BAY_MISMATCH", [po_ref])

        required_bay = _normalize("bay", po_row["bay"])
        if operator_bay_id is None:
            review.append(_finding("observed_bay", "MISSING_OPERATOR_INPUT", None, required_bay, [po_ref]))
        elif _normalize("bay", observed_bay_raw) != required_bay:
            hold.append(
                _finding(
                    "observed_bay",
                    "OBSERVED_BAY_MISMATCH",
                    _normalize("bay", observed_bay_raw),
                    required_bay,
                    [operator_bay_id, po_ref],
                )
            )

    # 5. Disposition precedence: unresolved identity > unmatched line > review > hold > match.
    if not identity_ok:
        verdict = "REVIEW"
        findings = review
    elif unmatched_finding is not None:
        verdict = "UNMATCHED"
        findings = [unmatched_finding]
    elif review:
        verdict = "REVIEW"
        findings = _ordered(review + hold)
    elif hold:
        verdict = "HOLD"
        findings = _ordered(hold)
    else:
        verdict = "MATCH"
        findings = []

    # 6. Deterministic confidence with the shared project formula.
    observations = dict(values)
    if "revision" in observations:
        observations["revision"] = revision_observations
    a_cross = min((1.0 / len(v) for v in observations.values() if v), default=0.0)
    c_fields = len(values) / len(REQUIRED_FIELDS)
    tier = LABEL_SOURCE_TIER if po_row is not None else "unconfirmed"
    confidence, _ = compute_calibrated_confidence(TIER_WEIGHTS[tier], a_cross, c_fields)

    decision_ids = [s["id"] for s in sources.as_list()]
    if verdict == "MATCH" and confidence < CONFIDENCE_HUMAN_GATE_THRESHOLD:
        verdict = "REVIEW"
        findings = [_finding("evidence", "LOW_EVIDENCE_SUFFICIENCY", None, None, decision_ids)]
    needs_human = verdict != "MATCH" or confidence < CONFIDENCE_HUMAN_GATE_THRESHOLD

    result_id = f"VERIFY-{case_id}"
    verification = {
        "verdict": verdict,
        "needs_human": needs_human,
        "po_id": po_id_out,
        "line": line_out,
        "review_id": f"REV-{case_id}" if needs_human else None,
        "confidence": {"kind": "heuristic_evidence_sufficiency", "value": confidence},
        "decision_source_ids": decision_ids or [absence_source()],
        "findings": findings,
        "next_action": _NEXT_ACTIONS[verdict],
    }

    impact = _delivery_impact(snapshot, case, case_index, po_row, sources)
    return {
        "schema_version": "1.0",
        "operation": "verify_delivery",
        "project_id": str(snapshot["project_id"]),
        "snapshot_id": snapshot_id,
        "result_id": result_id,
        "synthetic": bool(snapshot.get("synthetic", True)),
        "verification": verification,
        "impact": impact,
        "sources": sources.as_list(),
    }


_FIELD_ORDER = {name: i for i, name in enumerate((*REQUIRED_FIELDS, "observed_bay", "po_line", "evidence"))}


def _ordered(findings: list[dict]) -> list[dict]:
    """Order findings by field, keeping insertion order for one field."""
    return sorted(findings, key=lambda f: _FIELD_ORDER.get(f["field"], len(_FIELD_ORDER)))


def _delivery_impact(snapshot: dict, case: dict, case_index: int, po_row: dict | None, sources: _Sources) -> dict:
    """Schedule impact for a delivery: unavailable unless a matching dated scenario is selected."""
    selected = case.get("selected_scenario_id")
    pointer = (
        _pointer("cases", case_index, "selected_scenario_id")
        if "selected_scenario_id" in case
        else _pointer("cases", case_index)
    )
    if selected is None:
        selection_id = sources.add(
            "scenario-selection", "operator_input", CASES_DOCUMENT, CASES_VERSION, pointer, "No readiness scenario selected."
        )
        return _unavailable("NO_DATED_SCENARIO", [selection_id])

    selection_id = sources.add(
        "scenario-selection", "operator_input", CASES_DOCUMENT, CASES_VERSION, pointer, f"Selected scenario {selected}"
    )
    scenario = next((s for s in snapshot.get("scenarios", []) if s["id"] == selected), None)
    material = po_row.get("material_id") if po_row is not None else None
    if scenario is None or material is None or material not in scenario.get("overrides", {}):
        return _unavailable("SCENARIO_SOURCE_UNRESOLVED", [selection_id])
    impact = _scenario_impact(snapshot, scenario, sources)
    impact["source_ids"] = _distinct([selection_id, *impact["source_ids"]])
    return impact


def _unavailable(reason_code: str, source_ids: list[str]) -> dict:
    return {
        "status": "unavailable",
        "reason_code": reason_code,
        "confidence": {"kind": "heuristic_source_sufficiency", "value": 0},
        "source_ids": source_ids,
    }


def _handover_subgraph(snapshot: dict) -> tuple[dict[str, dict], list[str]]:
    """Map the handover's ancestor subgraph into the CPM solver's activity format."""
    rows = {row["id"]: row for row in snapshot["activities"]}
    handover_id = snapshot["handover_id"]
    if handover_id not in rows:
        raise ValueError(f"Handover milestone {handover_id} is not an activity")
    ancestors: set[str] = set()
    stack = [handover_id]
    while stack:
        node = stack.pop()
        if node in ancestors:
            continue
        ancestors.add(node)
        stack.extend(rows[node]["predecessors"])
    activities: dict[str, dict] = {}
    for aid in (row["id"] for row in snapshot["activities"] if row["id"] in ancestors):
        row = rows[aid]
        materials = list(row.get("materials") or [])
        if len(materials) > 1:
            raise ValueError(f"{aid}: the CPM solver supports one material gate per activity")
        activities[aid] = {"dur": int(row["duration"]), "preds": list(row["predecessors"]), "mat": materials[0] if materials else None}
    order = [row["id"] for row in snapshot["activities"] if row["id"] in ancestors]
    return activities, order


def _solve(snapshot: dict, overrides: dict[str, int]) -> tuple[int, dict[str, int], dict[str, int], dict[str, dict], list[str]]:
    activities, order = _handover_subgraph(snapshot)
    ready = {**{k: int(v) for k, v in snapshot["materials"].items()}, **{k: int(v) for k, v in overrides.items()}}
    unknown = set(overrides) - set(snapshot["materials"])
    if unknown:
        raise ValueError(f"Scenario overrides unknown materials: {sorted(unknown)}")
    _, es, ef, _, _, _, _ = solve_cpm(activities, ready)
    return ef[snapshot["handover_id"]], es, ef, activities, order


def controlling_activity_ids(snapshot: dict, overrides: dict[str, int]) -> list[str]:
    """Activities on every tied controlling path from handover back to the start, in snapshot order."""
    _, es, ef, activities, order = _solve(snapshot, overrides)
    controlling: set[str] = set()
    stack = [snapshot["handover_id"]]
    while stack:
        node = stack.pop()
        if node in controlling:
            continue
        controlling.add(node)
        stack.extend(p for p in activities[node]["preds"] if ef[p] == es[node])
    return [aid for aid in order if aid in controlling]


def _scenario_totals(snapshot: dict, scenario: dict, baseline_day: int) -> tuple[int, int, int, int]:
    handover, *_ = _solve(snapshot, scenario.get("overrides", {}))
    delay = max(handover - baseline_day, 0)
    exposure = delay * int(snapshot["delay_cost_cents_per_day"])
    return handover, delay, exposure, int(scenario.get("incremental_cost_cents", 0))


def _scenario_impact(snapshot: dict, scenario: dict, sources: _Sources) -> dict:
    snapshot_id = str(snapshot["snapshot_id"])
    baseline_day, *_ = _solve(snapshot, {})
    handover, delay, exposure, option_cost = _scenario_totals(snapshot, scenario, baseline_day)

    scenarios = snapshot.get("scenarios", [])
    index = next(i for i, s in enumerate(scenarios) if s["id"] == scenario["id"])
    notes = snapshot.get("source_notes", {})
    refs = [
        sources.add(
            f"scenario-{scenario['id']}",
            "project_record",
            PROJECT_DOCUMENT,
            snapshot_id,
            _pointer("scenarios", index),
            f"Scenario {scenario['id']} ({scenario['kind']}): material ready days {scenario.get('overrides', {})}",
        )
    ]
    if scenario.get("source_id") in notes:
        refs.append(
            sources.add(
                f"note-{scenario['source_id']}",
                "assumption",
                PROJECT_DOCUMENT,
                snapshot_id,
                _pointer("source_notes", scenario["source_id"]),
                notes[scenario["source_id"]],
            )
        )
    cost_source = snapshot.get("cost_source_id")
    if cost_source in notes:
        refs.append(
            sources.add(
                "cost-assumption",
                "assumption",
                PROJECT_DOCUMENT,
                snapshot_id,
                _pointer("source_notes", cost_source),
                notes[cost_source],
            )
        )
    for material, day in scenario.get("overrides", {}).items():
        refs.append(
            sources.add(
                f"material-{material}",
                "project_record",
                PROJECT_DOCUMENT,
                snapshot_id,
                _pointer("materials", material),
                f"{material} baseline ready Day {snapshot['materials'][material]}; scenario ready Day {day}",
            )
        )

    controlling = controlling_activity_ids(snapshot, scenario.get("overrides", {}))
    positions = {row["id"]: i for i, row in enumerate(snapshot["activities"])}
    for aid in controlling:
        row = snapshot["activities"][positions[aid]]
        refs.append(
            sources.add(
                f"activity-{aid}",
                "project_record",
                PROJECT_DOCUMENT,
                snapshot_id,
                _pointer("activities", positions[aid]),
                f"{aid} {row['name']}, {row['duration']} days",
            )
        )

    net_avoided: int | None = None
    compare_to = scenario.get("compare_to")
    if compare_to is not None:
        comparison = next((s for s in scenarios if s["id"] == compare_to), None)
        if comparison is None:
            raise KeyError(f"Comparison scenario {compare_to} not in snapshot {snapshot_id}")
        _, _, cmp_exposure, cmp_cost = _scenario_totals(snapshot, comparison, baseline_day)
        net_avoided = (cmp_exposure + cmp_cost) - (exposure + option_cost)
        cmp_index = next(i for i, s in enumerate(scenarios) if s["id"] == compare_to)
        refs.append(
            sources.add(
                f"scenario-{compare_to}",
                "project_record",
                PROJECT_DOCUMENT,
                snapshot_id,
                _pointer("scenarios", cmp_index),
                f"Comparison scenario {compare_to} ({comparison['kind']})",
            )
        )

    impact = {
        "status": "scenario",
        "scenario_id": scenario["id"],
        "basis": scenario["kind"],
        "baseline_handover_day": baseline_day,
        "scenario_handover_day": handover,
        "delay_days": delay,
        "controlling_activity_ids": controlling,
        "economics": {
            "currency": str(snapshot["currency"]),
            "exposure_cents": exposure,
            "option_cost_cents": option_cost,
            "comparison_scenario_id": compare_to,
            "net_avoided_cents": net_avoided,
        },
        # Every conditional input resolved from the snapshot; the basis states what kind of input it is.
        "confidence": {"kind": "heuristic_source_sufficiency", "value": 1.0},
        "source_ids": _distinct(refs),
    }
    return impact


def simulate_schedule_scenario(snapshot: dict, scenario_id: str) -> dict:
    """Return a ``simulate_schedule_impact`` envelope for one dated scenario in the snapshot."""
    scenario = next((s for s in snapshot.get("scenarios", []) if s["id"] == scenario_id), None)
    if scenario is None:
        raise KeyError(f"Unknown scenario_id {scenario_id!r} in snapshot {snapshot.get('snapshot_id')}")
    sources = _Sources()
    impact = _scenario_impact(snapshot, scenario, sources)
    return {
        "schema_version": "1.0",
        "operation": "simulate_schedule_impact",
        "project_id": str(snapshot["project_id"]),
        "snapshot_id": str(snapshot["snapshot_id"]),
        "result_id": f"SIM-{scenario_id}",
        "synthetic": bool(snapshot.get("synthetic", True)),
        "verification": None,
        "impact": impact,
        "sources": sources.as_list(),
    }


def referential_errors(envelope: dict) -> list[str]:
    """Check the runtime rules from contracts/README.md that JSON Schema cannot express."""
    errors: list[str] = []
    ids = [s.get("id") for s in envelope.get("sources", [])]
    seen: set[str] = set()
    for source_id in ids:
        if source_id in seen:
            errors.append(f"duplicate source id {source_id!r}")
        seen.add(source_id)

    references: list[tuple[str, str]] = []
    verification = envelope.get("verification")
    if verification:
        references += [("decision_source_ids", r) for r in verification.get("decision_source_ids", [])]
        for i, finding in enumerate(verification.get("findings", [])):
            references += [(f"findings[{i}]", r) for r in finding.get("source_ids", [])]
    impact = envelope.get("impact") or {}
    references += [("impact", r) for r in impact.get("source_ids", [])]
    for where, ref in references:
        if ref not in seen:
            errors.append(f"{where} references unknown source {ref!r}")

    snapshot_id = envelope.get("snapshot_id")
    for source in envelope.get("sources", []):
        if source.get("kind") == "project_record" and source.get("document_version") != snapshot_id:
            errors.append(
                f"source {source.get('id')!r} cites snapshot {source.get('document_version')!r}, "
                f"not the active snapshot {snapshot_id!r}"
            )
    return errors


def _main() -> int:
    import json
    from pathlib import Path

    from jsonschema import Draft202012Validator

    repo = Path(__file__).resolve().parents[2]
    schema = json.loads((repo / "contracts" / "result.schema.json").read_text(encoding="utf-8"))
    snapshot = json.loads((repo / "fixtures" / "project.json").read_text(encoding="utf-8"))
    cases = json.loads((repo / "fixtures" / "delivery_cases.json").read_text(encoding="utf-8"))["cases"]
    validator = Draft202012Validator(schema)

    def problems(envelope: dict) -> int:
        return sum(1 for _ in validator.iter_errors(envelope)) + len(referential_errors(envelope))

    failures = 0
    print(f"{'case':<5} {'expected':<10} {'verdict':<10} {'conf':>6}  reason codes")
    for index, case in enumerate(cases):
        env = verify_delivery_case(snapshot, case, case_index=index)
        v = env["verification"]
        codes = [f["reason_code"] for f in v["findings"]]
        ok = v["verdict"] == case["expected"]["verdict"] and codes == case["expected"]["reason_codes"]
        bad = problems(env)
        failures += (not ok) + bad
        flag = "ok" if ok and not bad else "FAIL"
        print(f"{case['id']:<5} {case['expected']['verdict']:<10} {v['verdict']:<10} {v['confidence']['value']:>6.4f}  {codes} {flag}")
    print()
    print(f"{'scenario':<16} {'handover':>8} {'delay':>5} {'exposure':>12} {'net avoided':>12}")
    for scenario in snapshot["scenarios"]:
        env = simulate_schedule_scenario(snapshot, scenario["id"])
        impact = env["impact"]
        econ = impact["economics"]
        bad = problems(env)
        failures += bad
        net = "-" if econ["net_avoided_cents"] is None else f"${econ['net_avoided_cents'] / 100:,.0f}"
        print(
            f"{scenario['id']:<16} {impact['scenario_handover_day']:>8} {impact['delay_days']:>5} "
            f"{'$' + format(econ['exposure_cents'] / 100, ',.0f'):>12} {net:>12}{'' if not bad else '  FAIL'}"
        )
    print()
    print("All envelopes schema-valid and referentially sound." if failures == 0 else f"{failures} problem(s) found.")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(_main())
