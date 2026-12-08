"""Deterministic PO/CSI compliance verifier and calibrated confidence engine."""

from __future__ import annotations

import re
from typing import Any, Literal

from app.cpm_engine import simulate_cascade
from app.models import (
    CascadeResult,
    Citation,
    DeliveryVerificationResult,
    ExtractedLabelEvidence,
    FieldDiff,
    SiteWalkDecision,
    SiteWalkResult,
)

CONFIDENCE_HUMAN_GATE_THRESHOLD = 0.78
LOW_OCR_CONF_THRESHOLD = 0.65

TIER_WEIGHTS = {
    "qr": 0.98,
    "dual_ocr_vlm": 0.94,
    "offline_ocr": 0.85,
    "timestamped_audio": 0.84,
    "degraded_vlm": 0.72,
    "unconfirmed": 0.50,
}


def compute_calibrated_confidence(
    w_tier: float,
    a_cross: float,
    c_fields: float,
) -> tuple[float, list[str]]:
    """Compute bounded calibrated confidence: clip(w_tier * (0.4 + 0.6*a) * (0.5 + 0.5*c), 0.0, 0.99)."""
    a_clamped = max(0.0, min(1.0, float(a_cross)))
    c_clamped = max(0.0, min(1.0, float(c_fields)))
    raw = float(w_tier) * (0.4 + 0.6 * a_clamped) * (0.5 + 0.5 * c_clamped)
    confidence = round(max(0.0, min(0.99, raw)), 4)

    reasons = [
        f"Source tier weight w_tier={w_tier:.2f}",
        f"Cross-source agreement a_cross={a_clamped:.2f}",
        f"Critical field completeness c_fields={c_clamped:.2f}",
    ]
    if confidence < CONFIDENCE_HUMAN_GATE_THRESHOLD:
        reasons.append(f"Calibrated confidence {confidence:.3f} < {CONFIDENCE_HUMAN_GATE_THRESHOLD:.2f} human-gate threshold")
    return confidence, reasons


def _norm_token(value: str | None) -> str:
    return (value or "").strip().upper()


def _norm_rev(value: str | None) -> str:
    cleaned = (value or "").strip()
    return re.sub(r"^rev[\s.:_-]*", "", cleaned, flags=re.IGNORECASE).upper()


def _norm_bay(value: str | None) -> str:
    cleaned = (value or "").strip()
    return re.sub(r"^bay[\s.:_-]*", "", cleaned, flags=re.IGNORECASE).upper()


def _match_material(
    materials: dict[str, dict[str, Any]],
    po_number: str | None,
    part_tag: str | None,
) -> tuple[str | None, dict[str, Any] | None]:
    """Match extracted PO number and/or part tag against project materials without guessing."""
    po_norm = _norm_token(po_number)
    tag_norm = _norm_token(part_tag)

    po_match: tuple[str, dict[str, Any]] | None = None
    tag_match: tuple[str, dict[str, Any]] | None = None

    for mid, mat in materials.items():
        if po_norm and _norm_token(mat.get("po_id")) == po_norm:
            po_match = (mid, mat)
        if tag_norm and _norm_token(mat.get("part_tag")) == tag_norm:
            tag_match = (mid, mat)

    if po_match and tag_match:
        return po_match
    if po_match:
        return po_match
    if tag_match:
        return tag_match
    return None, None


def _reconcile_label_evidence(
    ocr_evidence: ExtractedLabelEvidence,
    vlm_evidence: ExtractedLabelEvidence | None,
    qty_readings: list[int],
) -> tuple[dict[str, Any], list[int], list[str]]:
    """Combine OCR and optional VLM evidence without overwriting conflicts."""
    unique_qtys = list(dict.fromkeys(int(q) for q in qty_readings))
    if not unique_qtys and ocr_evidence.declared_qty is not None:
        unique_qtys = [int(ocr_evidence.declared_qty)]

    vlm_conflicts: list[str] = []
    if vlm_evidence is not None:
        if vlm_evidence.declared_qty is not None:
            vlm_qty = int(vlm_evidence.declared_qty)
            if unique_qtys and vlm_qty not in unique_qtys:
                unique_qtys.append(vlm_qty)
                vlm_conflicts.append("declared_qty")
            elif not unique_qtys:
                unique_qtys = [vlm_qty]

        for field_name, norm_fn in (
            ("po_number", _norm_token),
            ("part_tag", _norm_token),
            ("revision", _norm_rev),
        ):
            ocr_val = getattr(ocr_evidence, field_name)
            vlm_val = getattr(vlm_evidence, field_name)
            if ocr_val and vlm_val and norm_fn(ocr_val) != norm_fn(vlm_val):
                vlm_conflicts.append(field_name)

    fields = {
        "po_number": ocr_evidence.po_number or (vlm_evidence.po_number if vlm_evidence else None),
        "part_tag": ocr_evidence.part_tag or (vlm_evidence.part_tag if vlm_evidence else None),
        "revision": ocr_evidence.revision or (vlm_evidence.revision if vlm_evidence else None),
        "receiving_bay": ocr_evidence.receiving_bay or (vlm_evidence.receiving_bay if vlm_evidence else None),
    }
    return fields, unique_qtys, vlm_conflicts


def verify_delivery_against_project(
    *,
    observation_id: str,
    thread_id: str,
    project_data: dict,
    ocr_evidence: ExtractedLabelEvidence,
    qty_readings: list[int],
    ocr_mean_conf: float,
    ocr_citations: list[Citation],
    vlm_evidence: ExtractedLabelEvidence | None,
    observed_bay: str,
    shockwatch_triggered: bool,
    faces_redacted: int,
    privacy_blocked: bool,
    qr_decoded: bool,
    mode_used: str,
    latency_ms: float,
    estimated_cost_usd: float,
    redacted_image_id: str | None = None,
    dated_quote_delay_days: int | None = None,
    quote_source: str | None = None,
    fallback_reason: str | None = None,
) -> DeliveryVerificationResult:
    """Deterministically verify extracted gate-label evidence against project POs."""
    project_id = str(project_data.get("project_id", "indus_dc1"))
    materials: dict[str, dict[str, Any]] = project_data.get("materials", {})
    activities: dict[str, dict[str, Any]] = project_data.get("activities", {})

    fields, unique_qtys, vlm_conflicts = _reconcile_label_evidence(
        ocr_evidence, vlm_evidence, qty_readings
    )
    po_number = fields["po_number"]
    part_tag = fields["part_tag"]
    revision = fields["revision"]
    label_bay = fields["receiving_bay"]

    present_critical = sum(
        1 for val in (po_number, part_tag, revision) if val is not None and str(val).strip() != ""
    ) + (1 if len(unique_qtys) >= 1 else 0)
    c_fields = present_critical / 4.0

    has_qty_conflict = len(unique_qtys) > 1
    low_ocr_quality = (not qr_decoded) and (vlm_evidence is None) and (ocr_mean_conf < LOW_OCR_CONF_THRESHOLD)

    matched_mat_id, matched_mat = _match_material(materials, po_number, part_tag)
    field_diffs: list[FieldDiff] = []
    extra_reasons: list[str] = []
    citations = list(ocr_citations)

    if matched_mat is None:
        # Unreadable / degraded identity vs legible unknown PO/tag
        if (po_number is None and part_tag is None) or low_ocr_quality:
            verdict: Literal["MATCH", "HOLD", "REVIEW", "UNMATCHED", "CONFLICT"] = "REVIEW"
            w_tier = TIER_WEIGHTS["degraded_vlm"] if low_ocr_quality else TIER_WEIGHTS["offline_ocr"]
            a_cross = min(0.45, max(0.0, float(ocr_mean_conf)))
            c_eff = min(c_fields, 0.50 if (po_number is None and part_tag is None) else c_fields * 0.75)
            extra_reasons.append("Insufficient or low-contrast label identity; manual gate inspection required")
            recommended_action = "Route to human gate clerk for manual label inspection and draft RFI."
        else:
            verdict = "UNMATCHED"
            w_tier = TIER_WEIGHTS["unconfirmed"]
            a_cross = 0.0
            c_eff = c_fields
            extra_reasons.append("Extracted PO and part tag do not match any registered project material")
            recommended_action = "Quarantine unrecognized delivery at gate and draft RFI for procurement."

        field_diffs.append(
            FieldDiff(
                field="po_number",
                expected=None,
                observed=po_number,
                severity="REVIEW" if verdict == "REVIEW" else "UNMATCHED",
            )
        )
        field_diffs.append(
            FieldDiff(
                field="part_tag",
                expected=None,
                observed=part_tag,
                severity="REVIEW" if verdict == "REVIEW" else "UNMATCHED",
            )
        )
        if unique_qtys:
            field_diffs.append(
                FieldDiff(
                    field="declared_qty",
                    expected=None,
                    observed=", ".join(str(q) for q in unique_qtys),
                    severity="CONFLICT" if has_qty_conflict else "INFO",
                )
            )
    else:
        assert matched_mat_id is not None
        exp_po = str(matched_mat.get("po_id", ""))
        exp_tag = str(matched_mat.get("part_tag", ""))
        exp_rev = str(matched_mat.get("approved_revision", ""))
        exp_qty = int(matched_mat.get("expected_qty", 0))
        exp_bay = str(matched_mat.get("receiving_bay", ""))

        citations.append(
            Citation(
                kind="schedule_db",
                document=f"{project_id}.json",
                quote=(
                    f"{matched_mat_id}: PO={exp_po}, TAG={exp_tag}, "
                    f"REV={exp_rev}, QTY={exp_qty}, BAY={exp_bay}"
                ),
            )
        )

        mismatches: list[str] = []

        # PO check
        if po_number is None:
            field_diffs.append(FieldDiff(field="po_number", expected=exp_po, observed=None, severity="REVIEW"))
        elif _norm_token(po_number) != _norm_token(exp_po):
            mismatches.append("po_number")
            field_diffs.append(FieldDiff(field="po_number", expected=exp_po, observed=po_number, severity="HOLD"))
        else:
            field_diffs.append(FieldDiff(field="po_number", expected=exp_po, observed=po_number, severity="MATCH"))

        # Part tag check
        if part_tag is None:
            field_diffs.append(FieldDiff(field="part_tag", expected=exp_tag, observed=None, severity="REVIEW"))
        elif _norm_token(part_tag) != _norm_token(exp_tag):
            mismatches.append("part_tag")
            field_diffs.append(FieldDiff(field="part_tag", expected=exp_tag, observed=part_tag, severity="HOLD"))
        else:
            field_diffs.append(FieldDiff(field="part_tag", expected=exp_tag, observed=part_tag, severity="MATCH"))

        # Revision check
        if revision is None:
            field_diffs.append(FieldDiff(field="revision", expected=exp_rev, observed=None, severity="REVIEW"))
        elif _norm_rev(revision) != _norm_rev(exp_rev):
            mismatches.append("revision")
            field_diffs.append(FieldDiff(field="revision", expected=exp_rev, observed=revision, severity="HOLD"))
        else:
            field_diffs.append(FieldDiff(field="revision", expected=exp_rev, observed=revision, severity="MATCH"))

        # Quantity check (preserve ALL distinct readings without guessing!)
        if not unique_qtys:
            field_diffs.append(FieldDiff(field="declared_qty", expected=str(exp_qty), observed=None, severity="REVIEW"))
        elif has_qty_conflict:
            observed_qtys = ", ".join(str(q) for q in unique_qtys)
            field_diffs.append(
                FieldDiff(field="declared_qty", expected=str(exp_qty), observed=observed_qtys, severity="CONFLICT")
            )
        elif unique_qtys[0] != exp_qty:
            mismatches.append("declared_qty")
            field_diffs.append(
                FieldDiff(field="declared_qty", expected=str(exp_qty), observed=str(unique_qtys[0]), severity="HOLD")
            )
        else:
            field_diffs.append(
                FieldDiff(field="declared_qty", expected=str(exp_qty), observed=str(unique_qtys[0]), severity="MATCH")
            )

        # Receiving bay check (both physical observed_bay and label_bay)
        bay_mismatch = False
        effective_bay = observed_bay
        if label_bay is not None and _norm_bay(label_bay) != _norm_bay(exp_bay):
            bay_mismatch = True
            effective_bay = label_bay
        if observed_bay and _norm_bay(observed_bay) != _norm_bay(exp_bay):
            bay_mismatch = True
            effective_bay = observed_bay

        if bay_mismatch:
            mismatches.append("receiving_bay")
            field_diffs.append(
                FieldDiff(field="receiving_bay", expected=exp_bay, observed=effective_bay, severity="HOLD")
            )
        else:
            field_diffs.append(
                FieldDiff(
                    field="receiving_bay",
                    expected=exp_bay,
                    observed=effective_bay or label_bay or exp_bay,
                    severity="MATCH",
                )
            )

        if shockwatch_triggered:
            field_diffs.append(
                FieldDiff(field="shockwatch", expected="INTACT", observed="TRIGGERED (RED)", severity="HOLD")
            )

        # Determine verdict and confidence parameters
        if shockwatch_triggered or mismatches:
            verdict = "HOLD"
            if qr_decoded:
                w_tier = TIER_WEIGHTS["qr"]
            elif vlm_evidence is not None:
                w_tier = TIER_WEIGHTS["dual_ocr_vlm"]
            elif low_ocr_quality:
                w_tier = TIER_WEIGHTS["degraded_vlm"]
            else:
                w_tier = TIER_WEIGHTS["offline_ocr"]
            a_cross = 0.45 if (has_qty_conflict or vlm_conflicts) else (0.90 if not low_ocr_quality else 0.50)
            c_eff = c_fields
            if shockwatch_triggered:
                extra_reasons.append("ShockWatch impact indicator triggered red; mandatory HOLD")
            if mismatches:
                extra_reasons.append(f"PO/spec mismatches detected on: {', '.join(mismatches)}")
            recommended_action = (
                f"Place {matched_mat_id} shipment on HOLD and issue draft NCR for superintendent review."
            )
        elif has_qty_conflict or vlm_conflicts or low_ocr_quality or c_fields < 1.0:
            verdict = "REVIEW"
            if low_ocr_quality:
                w_tier = TIER_WEIGHTS["degraded_vlm"]
                a_cross = min(0.50, max(0.0, float(ocr_mean_conf)))
                c_eff = min(c_fields, 0.75)
                extra_reasons.append("Low-contrast/glare OCR degradation requires human verification")
            else:
                w_tier = TIER_WEIGHTS["dual_ocr_vlm"] if vlm_evidence is not None else TIER_WEIGHTS["offline_ocr"]
                a_cross = 0.45 if (has_qty_conflict or vlm_conflicts) else 0.85
                c_eff = c_fields
            if has_qty_conflict:
                extra_reasons.append(f"Conflicting quantity readings preserved without guessing: {unique_qtys}")
            if vlm_conflicts:
                extra_reasons.append(f"OCR vs VLM disagreement on: {', '.join(vlm_conflicts)}")
            if c_fields < 1.0:
                extra_reasons.append("One or more critical label fields missing")
            recommended_action = (
                f"Route {matched_mat_id} delivery to human REVIEW and draft RFI to resolve label ambiguity."
            )
        else:
            verdict = "MATCH"
            if qr_decoded:
                w_tier = TIER_WEIGHTS["qr"]
            elif vlm_evidence is not None:
                w_tier = TIER_WEIGHTS["dual_ocr_vlm"]
            else:
                w_tier = TIER_WEIGHTS["offline_ocr"]
            a_cross = 1.0
            c_eff = 1.0
            recommended_action = f"Accept {matched_mat_id} delivery at {exp_bay}."

    confidence, conf_reasons = compute_calibrated_confidence(w_tier, a_cross, c_eff)
    conf_reasons.extend(extra_reasons)
    if privacy_blocked:
        conf_reasons.append("External VLM blocked by local YuNet privacy guard")

    # Enforce low-confidence human gate even if label otherwise matched
    if verdict == "MATCH" and confidence < CONFIDENCE_HUMAN_GATE_THRESHOLD:
        verdict = "REVIEW"
        recommended_action = "Confidence below 0.78 threshold; route to human REVIEW."

    needs_human = (
        (confidence < CONFIDENCE_HUMAN_GATE_THRESHOLD)
        or (verdict != "MATCH")
        or shockwatch_triggered
    )

    cascade: CascadeResult | None = None
    if (
        verdict == "HOLD"
        and matched_mat_id is not None
        and dated_quote_delay_days is not None
        and dated_quote_delay_days > 0
    ):
        daily_cost = float(project_data.get("daily_delay_cost_usd", 180_000.0))
        base_assumption = str(
            project_data.get("assumption_source", "Synthetic demo assumption: $180,000/day")
        )
        assumption = f"{quote_source} | {base_assumption}" if quote_source else base_assumption
        cascade = simulate_cascade(
            activities=activities,
            materials=materials,
            material_id=matched_mat_id,
            extra_delay_days=int(dated_quote_delay_days),
            daily_delay_cost_usd=daily_cost,
            assumption_source=assumption,
        )
        if quote_source:
            citations.append(Citation(kind="replacement_quote", document=observation_id, quote=quote_source))

    return DeliveryVerificationResult(
        project_id=project_id,
        observation_id=observation_id,
        verdict=verdict,
        po_id=matched_mat.get("po_id") if matched_mat else None,
        material_id=matched_mat_id,
        field_diffs=field_diffs,
        citations=citations,
        confidence=confidence,
        confidence_reasons=conf_reasons,
        faces_redacted=faces_redacted,
        privacy_blocked=privacy_blocked,
        shockwatch_triggered=shockwatch_triggered,
        mode_used=mode_used,
        fallback_reason=fallback_reason if mode_used == "offline_fallback" else None,
        latency_ms=latency_ms,
        estimated_cost_usd=estimated_cost_usd,
        needs_human=needs_human,
        thread_id=thread_id,
        redacted_image_id=redacted_image_id,
        recommended_action=recommended_action,
        cascade=cascade,
    )


def verify_sitewalk_decisions(
    *,
    thread_id: str,
    project_data: dict,
    decisions: list[SiteWalkDecision],
    citations: list[Citation],
    mode_used: str,
    latency_ms: float,
    estimated_cost_usd: float,
) -> SiteWalkResult:
    """Resolve spoken site-walk decisions against project materials and run CPM cascades."""
    project_id = str(project_data.get("project_id", "indus_dc1"))
    activities: dict[str, dict[str, Any]] = project_data.get("activities", {})
    materials: dict[str, dict[str, Any]] = project_data.get("materials", {})
    daily_cost = float(project_data.get("daily_delay_cost_usd", 180_000.0))
    assumption_source = str(
        project_data.get("assumption_source", "Synthetic demo assumption: $180,000/day")
    )

    po_to_mat = {
        _norm_token(mat.get("po_id")): mid
        for mid, mat in materials.items()
        if mat.get("po_id")
    }

    resolved_decisions: list[SiteWalkDecision] = []
    cascades: list[CascadeResult] = []
    matched_count = 0
    complete_count = 0

    for decision in decisions:
        mat_id = decision.material_id if decision.material_id in materials else None
        if mat_id is None and decision.target_po:
            mat_id = po_to_mat.get(_norm_token(decision.target_po))

        updated = decision.model_copy(update={"material_id": mat_id or decision.material_id})
        resolved_decisions.append(updated)

        if mat_id is not None and mat_id in materials:
            matched_count += 1
            if decision.estimated_delay_days > 0:
                cascades.append(
                    simulate_cascade(
                        activities=activities,
                        materials=materials,
                        material_id=mat_id,
                        extra_delay_days=int(decision.estimated_delay_days),
                        daily_delay_cost_usd=daily_cost,
                        assumption_source=assumption_source,
                    )
                )

        if (
            bool(decision.quote.strip())
            and decision.end_sec > decision.start_sec
            and decision.estimated_delay_days > 0
            and (mat_id is not None or decision.target_po is not None)
        ):
            complete_count += 1

    total = len(decisions)
    a_cross = (matched_count / total) if total > 0 else 0.0
    c_fields = (complete_count / total) if (total > 0 and citations) else 0.0
    confidence, _ = compute_calibrated_confidence(
        TIER_WEIGHTS["timestamped_audio"],
        a_cross,
        c_fields,
    )

    return SiteWalkResult(
        project_id=project_id,
        decisions=resolved_decisions,
        citations=list(citations),
        confidence=confidence,
        needs_human=True,
        thread_id=thread_id,
        cascades=cascades,
        mode_used=mode_used,
        fallback_reason=_fallback_notice(citations) if mode_used == "offline_fallback" else None,
        latency_ms=latency_ms,
        estimated_cost_usd=estimated_cost_usd,
    )


def _fallback_notice(citations: list[Citation]) -> str | None:
    """Return the visible fallback notice recorded by the audio extractor, if any."""
    for citation in citations:
        if citation.kind == "fallback_notice":
            return citation.quote
    return None
