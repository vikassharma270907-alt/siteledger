"""Strict Pydantic v2 schemas for SiteLedger (schema_version='1.0')."""

from __future__ import annotations

from typing import Any, Literal, Optional
from pydantic import BaseModel, Field


class Citation(BaseModel):
    """Source-linked citation pointing to exact document, page/line, bbox, or audio timestamp."""

    kind: str = Field(description="Citation source kind (e.g. label_ocr, vlm_vision, po_pdf, csi_spec, audio_walk, schedule_db).")
    document: str = Field(description="Opaque artifact ID, document filename, or fixture ID.")
    page: Optional[int] = Field(default=None, description="1-indexed PDF page number, if applicable.")
    line: Optional[int] = Field(default=None, description="1-indexed line number within document/page, if applicable.")
    quote: str = Field(description="Verbatim extracted or ledger text.")
    bbox: Optional[list[int]] = Field(default=None, description="Pixel bounding box [x, y, w, h] in image space.")
    audio_timestamp: Optional[str] = Field(default=None, description="Audio time span e.g. '[00:42-00:54]'.")


class FieldDiff(BaseModel):
    """Comparison row between expected PO/submittal record and observed field evidence."""

    field: str
    expected: Optional[str] = None
    observed: Optional[str] = None
    severity: Literal["MATCH", "HOLD", "REVIEW", "UNMATCHED", "CONFLICT", "INFO"]


class ExtractedLabelEvidence(BaseModel):
    """Strict JSON schema for multimodal/OCR label extraction (never includes compliance verdicts)."""

    po_number: Optional[str] = Field(default=None, description="Exact PO reference printed on label, or null if absent.")
    part_tag: Optional[str] = Field(default=None, description="Equipment tag or model number, verbatim.")
    revision: Optional[str] = Field(default=None, description="Exact revision letter/code (e.g., 'Rev B'), or null.")
    declared_qty: Optional[int] = Field(default=None, description="Integer quantity printed on label, or null.")
    receiving_bay: Optional[str] = Field(default=None, description="Printed receiving bay/dock on label, or null.")
    verbatim_quotes: list[str] = Field(default_factory=list, description="Exact lines read from label as audit citations.")


class ExtractedAudioEvidence(BaseModel):
    """Strict JSON schema for site-walk audio extraction (only cited quotes & candidate entities)."""

    decisions: list["SiteWalkDecision"] = Field(default_factory=list)
    transcript_quotes: list[str] = Field(default_factory=list)


class ActivityBar(BaseModel):
    """Baseline vs scenario schedule metrics for a single CPM activity."""

    activity_id: str
    name: str
    dur: int
    preds: list[str]
    mat: Optional[str] = None
    base_es: int
    base_ef: int
    base_ls: int
    base_lf: int
    base_tf: int
    new_es: int
    new_ef: int
    new_ls: int
    new_lf: int
    new_tf: int
    slip_days: int
    is_critical: bool
    is_baseline_critical: bool


class RecoveryOption(BaseModel):
    """Ranked deterministic recovery option computed from material expedite rates."""

    material_id: str
    action: str
    recover_days: int
    recovery_cost_usd: float
    avoided_exposure_usd: float
    net_savings_usd: float
    resulting_handover_day: int
    unrecovered_days: int


class CascadeResult(BaseModel):
    """Deterministic CPM delay cascade & recovery economics output."""

    schema_version: str = "1.0"
    synthetic: bool = True
    material_id: Optional[str] = None
    extra_delay_days: int = 0
    baseline_handover_day: int
    new_handover_day: int
    net_slip_days: int
    financial_exposure_usd: float
    assumption_source: str
    slipped_activities: dict[str, int] = Field(default_factory=dict)
    new_critical_path: list[str] = Field(default_factory=list)
    best_recovery_summary: str
    recovery_cost_usd: float
    net_savings_usd: float
    unrecovered_days: int = 0
    activity_bars: list[ActivityBar] = Field(default_factory=list)
    recovery_options: list[RecoveryOption] = Field(default_factory=list)


class DeliveryVerificationResult(BaseModel):
    """Complete deterministic gate verification verdict with citations, privacy guard, and cascade."""

    schema_version: str = "1.0"
    synthetic: bool = True
    project_id: str = "indus_dc1"
    observation_id: str
    verdict: Literal["MATCH", "HOLD", "REVIEW", "UNMATCHED", "CONFLICT"]
    po_id: Optional[str] = None
    material_id: Optional[str] = None
    field_diffs: list[FieldDiff] = Field(default_factory=list)
    citations: list[Citation] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0)
    confidence_reasons: list[str] = Field(default_factory=list)
    faces_redacted: int = 0
    privacy_blocked: bool = False
    shockwatch_triggered: bool = False
    mode_used: str = "offline"
    fallback_reason: Optional[str] = None
    latency_ms: float = 0.0
    estimated_cost_usd: float = 0.0
    needs_human: bool
    thread_id: str
    redacted_image_id: Optional[str] = None
    recommended_action: Optional[str] = None
    cascade: Optional[CascadeResult] = None


class SiteWalkDecision(BaseModel):
    """Single timestamped site-walk spoken conflict candidate."""

    quote: str
    start_sec: float
    end_sec: float
    target_po: Optional[str] = None
    material_id: Optional[str] = None
    conflict_type: str
    estimated_delay_days: int


class SiteWalkResult(BaseModel):
    """Structured site-walk audio verification response."""

    schema_version: str = "1.0"
    synthetic: bool = True
    project_id: str = "indus_dc1"
    decisions: list[SiteWalkDecision] = Field(default_factory=list)
    citations: list[Citation] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0)
    needs_human: bool
    thread_id: str
    cascades: list[CascadeResult] = Field(default_factory=list)
    mode_used: str = "offline"
    fallback_reason: Optional[str] = None
    latency_ms: float = 0.0
    estimated_cost_usd: float = 0.0


class RiskRadarItem(BaseModel):
    """Breaking-point risk score entry for a single project material."""

    material_id: str
    material_name: str = ""
    po_id: str = ""
    csi_section: str = ""
    activity_id: str
    eta_day: int
    roj_day: int
    breaking_point_days: int
    confidence: float
    risk_score: float
    silent_killer_flag: bool


class RiskRadarResponse(BaseModel):
    """Typed envelope returned by get_risk_radar and /api/risk-radar."""

    schema_version: str = "1.0"
    synthetic: bool = True
    project_id: str
    baseline_handover_day: int
    items: list[RiskRadarItem]


class ApprovalResult(BaseModel):
    """Result of resuming a paused LangGraph approval checkpoint."""

    schema_version: str = "1.0"
    synthetic: bool = True
    thread_id: str
    idempotency_key: str
    action_executed: Literal["NCR_ISSUED", "RFI_DRAFTED", "CANCELLED"]
    draft_id: str
    audit_hash_sha256: str
    prev_hash_sha256: str
    duplicate_prevented: bool = False
    approver_id: str = "SUPT-INDUS-01"
    notes: str = ""
    draft_payload: dict[str, Any] = Field(default_factory=dict)


class PendingApprovalItem(BaseModel):
    """Paused LangGraph checkpoint waiting in the local Approval Inbox."""

    thread_id: str
    created_at: str
    project_id: str
    po_id: Optional[str] = None
    material_id: Optional[str] = None
    verdict: str
    confidence: float
    financial_exposure_usd: float = 0.0
    recommended_action: str
    status: Literal["PENDING", "APPROVED", "EDITED", "REJECTED"] = "PENDING"
    summary: str
    source_kind: str = "gate_photo"


class AuditLogEntry(BaseModel):
    """Single immutable SHA-256 hash-chained SQLite audit record."""

    seq: int
    created_at: str
    thread_id: str
    idempotency_key: str
    approver_id: str
    decision: str
    action_executed: str
    draft_id: str
    payload_hash: str
    prev_hash: str
    entry_hash: str
    notes: str = ""
    draft_payload: dict[str, Any] = Field(default_factory=dict)


class AuditTrailResponse(BaseModel):
    """Audit ledger response with full chain verification boolean."""

    schema_version: str = "1.0"
    synthetic: bool = True
    chain_verified: bool
    entry_count: int
    entries: list[AuditLogEntry]


class PdfQuarantineFinding(BaseModel):
    """Single quarantined hidden/tiny/injection text span detected in a PDF."""

    page: int
    reason: str
    snippet: str
    font_size: Optional[float] = None
    color_hex: Optional[str] = None


class PdfInspectResult(BaseModel):
    """Result of PyMuPDF PDF inspection and prompt-injection quarantine."""

    schema_version: str = "1.0"
    synthetic: bool = True
    document: str
    total_pages: int
    clean_lines_count: int
    clean_preview: list[str]
    quarantined_count: int
    quarantined_findings: list[PdfQuarantineFinding]
    injection_detected: bool


class FixtureSummary(BaseModel):
    """Catalog metadata for a registered fixture or media artifact."""

    fixture_id: str
    kind: Literal["photo", "audio", "pdf"]
    title: str
    description: str
    default_bay: str = "Bay A"
    material_id: Optional[str] = None
    expected_verdict: Optional[str] = None
    media_id: str


class CatchByItem(BaseModel):
    """Catch-by date for one material: the last day a problem can be found and still be fixed without moving handover."""

    material_id: str
    material_name: str = ""
    po_id: str = ""
    activity_id: str = Field(description="First activity that needs the material (earliest latest start).")
    activity_name: str = ""
    arrival_day: int = Field(description="Baseline material arrival (ETA) day.")
    latest_start_day: int = Field(description="Latest start of that activity without moving handover (CPM backward pass).")
    fix_days: Optional[int] = Field(default=None, description="Recorded days from finding a problem to a usable replacement on site.")
    problem: Optional[str] = None
    catch_by_day: Optional[int] = Field(default=None, description="latest_start_day - fix_days: last day the problem can be found without moving handover.")
    gate_margin_days: Optional[int] = Field(default=None, description="catch_by_day - arrival_day. Negative means a gate check on arrival is too late.")
    days_left: Optional[int] = Field(default=None, description="catch_by_day - as_of_day, when as_of_day is given.")
    status: Literal["IN_TIME", "GATE_TOO_LATE", "WINDOW_CLOSED", "NO_FIX_DATA"]
    handover_day_if_found_at_gate: Optional[int] = Field(default=None, description="Handover day from a full CPM recompute if the problem is found at the gate on arrival.")
    slip_days_if_found_at_gate: Optional[int] = None
    exposure_usd_if_found_at_gate: Optional[float] = None
    needs_human: bool
    recommended_action: str
    citations: list[Citation] = Field(default_factory=list)


class CatchByPlanResponse(BaseModel):
    """Typed envelope returned by plan_catch_by_dates and /api/catch-by."""

    schema_version: str = "1.0"
    synthetic: bool = True
    project_id: str
    as_of_day: Optional[int] = None
    baseline_handover_day: int
    daily_delay_cost_usd: float
    assumption_source: str = ""
    method: str = (
        "catch_by_day = latest_start(first activity needing the material) - fix_days; "
        "handover impact verified by full CPM recompute"
    )
    items: list[CatchByItem]
