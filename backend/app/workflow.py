"""LangGraph durable approval workflow and shared domain service layer."""

from __future__ import annotations

import hashlib
import os
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator, Literal, Optional, TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from app import audit_db, cpm_engine, data_loader, extractors, privacy, verifier
from app.models import (
    ApprovalResult,
    CascadeResult,
    DeliveryVerificationResult,
    PdfInspectResult,
    PendingApprovalItem,
    RiskRadarResponse,
    SiteWalkResult,
)

BACKEND_DIR = Path(__file__).resolve().parent.parent
DEFAULT_CHECKPOINT_DB = BACKEND_DIR / "data" / "langgraph_checkpoints.db"
UPLOADS_DIR = BACKEND_DIR / "data" / "uploads"


class ApprovalGraphState(TypedDict, total=False):
    """LangGraph state persisted across interrupt() and Command(resume=...)."""

    thread_id: str
    project_id: str
    po_id: Optional[str]
    material_id: Optional[str]
    verdict: str
    confidence: float
    financial_exposure_usd: float
    recommended_action: str
    summary: str
    source_kind: str
    needs_human: bool
    context_payload: dict[str, Any]
    decision: Optional[str]
    approver_id: Optional[str]
    notes: str
    approval_result: Optional[dict[str, Any]]


def get_trusted_approver_id() -> str:
    """Resolve trusted approver identity solely from local server configuration."""
    return os.environ.get("SITELEDGER_APPROVER_ID", "SUPT-INDUS-01").strip() or "SUPT-INDUS-01"


def get_uploads_dir() -> Path:
    """Resolve the uploaded-media directory at call time.

    Precedence: SITELEDGER_UPLOADS_DIR, then SITELEDGER_TEMP_DIR/uploads, then backend/data/uploads.
    """
    explicit = os.environ.get("SITELEDGER_UPLOADS_DIR", "").strip()
    if explicit:
        return Path(explicit)
    temp_root = os.environ.get("SITELEDGER_TEMP_DIR", "").strip()
    if temp_root:
        return Path(temp_root) / "uploads"
    return UPLOADS_DIR


def get_checkpoint_db_path() -> Path:
    """Resolve LangGraph SqliteSaver checkpoint database path."""
    raw = os.environ.get("SITELEDGER_CHECKPOINT_DB", "").strip()
    path = Path(raw) if raw else DEFAULT_CHECKPOINT_DB
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _action_for_decision(decision: str, verdict: str) -> Literal["NCR_ISSUED", "RFI_DRAFTED", "CANCELLED"]:
    if decision == "reject":
        return "CANCELLED"
    if verdict in ("HOLD", "CONFLICT"):
        return "NCR_ISSUED"
    return "RFI_DRAFTED"


def _deterministic_draft_id(thread_id: str, action_executed: str) -> str:
    prefix = {
        "NCR_ISSUED": "NCR",
        "RFI_DRAFTED": "RFI",
        "CANCELLED": "CAN",
    }[action_executed]
    digest = hashlib.sha256(thread_id.encode("utf-8")).hexdigest()[:8].upper()
    return f"{prefix}-{digest}"


def _build_draft_payload(
    *,
    thread_id: str,
    project_id: str,
    po_id: Optional[str],
    material_id: Optional[str],
    verdict: str,
    source_kind: str,
    summary: str,
    financial_exposure_usd: float,
    action_executed: str,
    decision: str,
    notes: str,
    context_payload: dict[str, Any],
) -> dict[str, Any]:
    """Build deterministic local advisory draft payload (no timestamps or external calls)."""
    return {
        "advisory_only": True,
        "external_dispatch": False,
        "thread_id": thread_id,
        "project_id": project_id,
        "po_id": po_id,
        "material_id": material_id,
        "verdict": verdict,
        "source_kind": source_kind,
        "summary": summary,
        "financial_exposure_usd": float(financial_exposure_usd),
        "draft_kind": action_executed,
        "decision": decision,
        "notes": notes,
        "context": context_payload,
    }


def _human_gate_node(state: ApprovalGraphState) -> dict[str, Any]:
    if not state.get("needs_human", True):
        return {}
    resume_payload = interrupt(
        {
            "thread_id": state["thread_id"],
            "project_id": state.get("project_id", "indus_dc1"),
            "po_id": state.get("po_id"),
            "material_id": state.get("material_id"),
            "verdict": state.get("verdict", "REVIEW"),
            "recommended_action": state.get("recommended_action", "RFI_DRAFTED"),
            "summary": state.get("summary", ""),
        }
    )
    if not isinstance(resume_payload, dict):
        raise ValueError("Resume payload must be a dict containing 'decision'")
    decision = str(resume_payload.get("decision") or "").strip().lower()
    if decision not in ("approve", "edit", "reject"):
        raise ValueError(f"Unsupported approval decision: {decision}")
    # Trusted approver identity is ALWAYS derived server-side, never trusted from client/LLM input.
    approver_id = get_trusted_approver_id()
    notes = str(resume_payload.get("notes") or "")
    return {
        "decision": decision,
        "approver_id": approver_id,
        "notes": notes,
    }


def _commit_audit_node(state: ApprovalGraphState) -> dict[str, Any]:
    """Commit local advisory draft strictly downstream of interrupt()."""
    if not state.get("needs_human", True):
        return {}
    decision = state.get("decision")
    if not decision:
        return {}

    thread_id = state["thread_id"]
    verdict = state.get("verdict", "REVIEW")
    action_executed = _action_for_decision(decision, verdict)
    draft_id = _deterministic_draft_id(thread_id, action_executed)
    notes = str(state.get("notes") or "")
    approver_id = get_trusted_approver_id()
    idempotency_key = f"{thread_id}:{decision}"
    draft_payload = _build_draft_payload(
        thread_id=thread_id,
        project_id=state.get("project_id", "indus_dc1"),
        po_id=state.get("po_id"),
        material_id=state.get("material_id"),
        verdict=verdict,
        source_kind=state.get("source_kind", "gate_photo"),
        summary=state.get("summary", ""),
        financial_exposure_usd=float(state.get("financial_exposure_usd", 0.0)),
        action_executed=action_executed,
        decision=decision,
        notes=notes,
        context_payload=dict(state.get("context_payload") or {}),
    )
    result = audit_db.commit_audit_idempotent(
        thread_id=thread_id,
        idempotency_key=idempotency_key,
        approver_id=approver_id,
        decision=decision,
        action_executed=action_executed,
        draft_id=draft_id,
        draft_payload=draft_payload,
        notes=notes,
    )
    return {"approval_result": result.model_dump()}


@contextmanager
def _compiled_graph() -> Iterator[Any]:
    ckpt_path = get_checkpoint_db_path()
    conn = sqlite3.connect(str(ckpt_path), timeout=30.0, check_same_thread=False)
    try:
        conn.execute("PRAGMA journal_mode=WAL;")
        saver = SqliteSaver(conn)
        saver.setup()

        builder = StateGraph(ApprovalGraphState)
        builder.add_node("human_gate", _human_gate_node)
        builder.add_node("commit_audit", _commit_audit_node)
        builder.add_edge(START, "human_gate")
        builder.add_edge("human_gate", "commit_audit")
        builder.add_edge("commit_audit", END)

        yield builder.compile(checkpointer=saver)
    finally:
        conn.close()


def pause_for_human_gate(
    *,
    thread_id: str,
    project_id: str,
    po_id: Optional[str],
    material_id: Optional[str],
    verdict: str,
    confidence: float,
    financial_exposure_usd: float,
    recommended_action: str,
    summary: str,
    source_kind: str = "gate_photo",
    context_payload: dict[str, Any] | None = None,
) -> PendingApprovalItem:
    """Persist pending approval item and pause LangGraph thread at interrupt()."""
    created_at = datetime.now(timezone.utc).isoformat()
    context = dict(context_payload or {})
    item = PendingApprovalItem(
        thread_id=thread_id,
        created_at=created_at,
        project_id=project_id,
        po_id=po_id,
        material_id=material_id,
        verdict=verdict,
        confidence=float(confidence),
        financial_exposure_usd=float(financial_exposure_usd),
        recommended_action=recommended_action,
        status="PENDING",
        summary=summary,
        source_kind=source_kind,
    )
    audit_db.upsert_pending_approval(item, payload=context)

    initial_state: ApprovalGraphState = {
        "thread_id": thread_id,
        "project_id": project_id,
        "po_id": po_id,
        "material_id": material_id,
        "verdict": verdict,
        "confidence": float(confidence),
        "financial_exposure_usd": float(financial_exposure_usd),
        "recommended_action": recommended_action,
        "summary": summary,
        "source_kind": source_kind,
        "needs_human": True,
        "context_payload": context,
    }
    config = {"configurable": {"thread_id": thread_id}}
    with _compiled_graph() as graph:
        graph.invoke(initial_state, config)

    return item


def resume_approval(
    thread_id: str,
    decision: Literal["approve", "reject", "edit"],
    notes: str = "",
) -> ApprovalResult:
    """Resume a paused LangGraph checkpoint idempotently and commit audit log entry."""
    if decision not in ("approve", "edit", "reject"):
        raise ValueError(f"Unsupported approval decision: {decision}")

    audit_db.init_db()
    idempotency_key = f"{thread_id}:{decision}"

    pending_record = audit_db.get_pending_approval(thread_id)
    existing_same_key = audit_db.get_audit_by_idempotency_key(idempotency_key)
    existing_any_for_thread = audit_db.get_audit_for_thread(thread_id)

    if existing_same_key is not None:
        if pending_record is not None:
            item, context_payload = pending_record
            action_executed = _action_for_decision(decision, item.verdict)
            draft_id = _deterministic_draft_id(thread_id, action_executed)
            draft_payload = _build_draft_payload(
                thread_id=thread_id,
                project_id=item.project_id,
                po_id=item.po_id,
                material_id=item.material_id,
                verdict=item.verdict,
                source_kind=item.source_kind,
                summary=item.summary,
                financial_exposure_usd=item.financial_exposure_usd,
                action_executed=action_executed,
                decision=decision,
                notes=notes,
                context_payload=context_payload,
            )
            return audit_db.commit_audit_idempotent(
                thread_id=thread_id,
                idempotency_key=idempotency_key,
                approver_id=get_trusted_approver_id(),
                decision=decision,
                action_executed=action_executed,
                draft_id=draft_id,
                draft_payload=draft_payload,
                notes=notes,
            )
        if notes != existing_same_key.notes:
            raise ValueError("Idempotency key conflict: payload mismatch")
        return ApprovalResult(
            thread_id=existing_same_key.thread_id,
            idempotency_key=existing_same_key.idempotency_key,
            action_executed=existing_same_key.action_executed,  # type: ignore[arg-type]
            draft_id=existing_same_key.draft_id,
            audit_hash_sha256=existing_same_key.entry_hash,
            prev_hash_sha256=existing_same_key.prev_hash,
            duplicate_prevented=True,
            approver_id=existing_same_key.approver_id,
            notes=existing_same_key.notes,
            draft_payload=existing_same_key.draft_payload,
        )

    if existing_any_for_thread is not None:
        raise ValueError(
            f"Approval thread {thread_id} already finalized with decision '{existing_any_for_thread.decision}'"
        )

    config = {"configurable": {"thread_id": thread_id}}
    with _compiled_graph() as graph:
        snapshot = graph.get_state(config)
        has_checkpoint = bool(snapshot and (snapshot.values or snapshot.next))
        if not has_checkpoint and pending_record is None:
            raise KeyError(f"Unknown approval thread_id: {thread_id}")

        if snapshot and snapshot.next:
            out = graph.invoke(
                Command(
                    resume={
                        "decision": decision,
                        "approver_id": get_trusted_approver_id(),
                        "notes": notes,
                    }
                ),
                config,
            )
            result_dict = out.get("approval_result") if isinstance(out, dict) else None
            if result_dict:
                return ApprovalResult.model_validate(result_dict)

    # Fallback if checkpoint already progressed without audit row (should not occur normally)
    if pending_record is None:
        raise KeyError(f"Unknown approval thread_id: {thread_id}")
    item, context_payload = pending_record
    action_executed = _action_for_decision(decision, item.verdict)
    draft_id = _deterministic_draft_id(thread_id, action_executed)
    draft_payload = _build_draft_payload(
        thread_id=thread_id,
        project_id=item.project_id,
        po_id=item.po_id,
        material_id=item.material_id,
        verdict=item.verdict,
        source_kind=item.source_kind,
        summary=item.summary,
        financial_exposure_usd=item.financial_exposure_usd,
        action_executed=action_executed,
        decision=decision,
        notes=notes,
        context_payload=context_payload,
    )
    return audit_db.commit_audit_idempotent(
        thread_id=thread_id,
        idempotency_key=idempotency_key,
        approver_id=get_trusted_approver_id(),
        decision=decision,
        action_executed=action_executed,
        draft_id=draft_id,
        draft_payload=draft_payload,
        notes=notes,
    )


def _save_upload_artifact(file_bytes: bytes, filename: str | None, kind: str) -> tuple[str, Path]:
    uploads_dir = get_uploads_dir()
    uploads_dir.mkdir(parents=True, exist_ok=True)
    suffix = Path(filename or "").suffix.lower()
    if not suffix:
        suffix = {"photo": ".png", "audio": ".wav", "pdf": ".pdf"}.get(kind, ".bin")
    artifact_id = f"UPL-{uuid.uuid4().hex[:10].upper()}"
    target = (uploads_dir / f"{artifact_id}{suffix}").resolve()
    target.write_bytes(file_bytes)
    mime = audit_db.infer_mime_type(target, kind=kind)
    audit_db.register_media(artifact_id, target, mime, source_kind="upload")
    return artifact_id, target


def _resolve_artifact_and_meta(
    artifact_id: str,
    *,
    expected_kind: str | None = None,
) -> tuple[Path, dict[str, Any]]:
    audit_db.init_db()
    meta: dict[str, Any] = {}
    try:
        meta = data_loader.resolve_fixture(artifact_id)
    except Exception:
        meta = {}

    record = audit_db.get_media_record(artifact_id)
    if record is not None:
        path = Path(record["path"])
        if path.exists():
            return path, meta

    if meta and meta.get("filename"):
        candidate = (audit_db.FIXTURES_DIR / str(meta["filename"])).resolve()
        if candidate.is_relative_to(audit_db.FIXTURES_DIR.resolve()) and candidate.exists():
            mime = audit_db.infer_mime_type(candidate, kind=expected_kind or meta.get("kind"))
            audit_db.register_media(artifact_id, candidate, mime, source_kind="fixture")
            return candidate, meta

    raise KeyError(f"Unknown artifact_id: {artifact_id}")


def _default_recommended_action(verdict: str) -> str:
    if verdict in ("HOLD", "CONFLICT"):
        return "NCR_ISSUED"
    return "RFI_DRAFTED"


def run_verify_photo(
    artifact_id: Optional[str] = None,
    receiving_bay: str = "Bay A",
    mode: Literal["hybrid", "offline"] = "offline",
    project_id: Optional[str] = None,
    *,
    file_bytes: bytes | None = None,
    filename: str | None = None,
) -> DeliveryVerificationResult:
    """Shared photo gate verification service used by both MCP and FastAPI."""
    audit_db.init_db()
    if file_bytes is not None:
        doc_id, image_path = _save_upload_artifact(file_bytes, filename, kind="photo")
        fixture_meta: dict[str, Any] = {}
    elif artifact_id:
        doc_id = artifact_id
        image_path, fixture_meta = _resolve_artifact_and_meta(artifact_id, expected_kind="photo")
    else:
        raise ValueError("Either artifact_id/fixture_id or an uploaded file is required")

    effective_project_id = project_id or str(fixture_meta.get("project_id") or "indus_dc1")
    if project_id == "indus_dc1" and fixture_meta.get("project_id"):
        effective_project_id = str(fixture_meta["project_id"])

    project_data = data_loader.load_project(effective_project_id)
    pipeline_out = extractors.extract_label_pipeline(
        str(image_path),
        document_id=doc_id,
        mode=mode,
    )

    redacted_image_id: str | None = None
    redacted_path = pipeline_out.get("redacted_path") or pipeline_out.get("redacted_image_path")
    if redacted_path and Path(str(redacted_path)).exists():
        redacted_image_id = f"RED-{doc_id}-{uuid.uuid4().hex[:6].upper()}"
        audit_db.register_media(
            redacted_image_id,
            Path(str(redacted_path)),
            "image/png",
            source_kind="redacted",
        )

    observation_id = f"OBS-{uuid.uuid4().hex[:10].upper()}"
    thread_id = f"THR-{doc_id}-{uuid.uuid4().hex[:8].upper()}"

    raw_delay = fixture_meta.get("replacement_delay_days")
    dated_quote_delay_days = int(raw_delay) if isinstance(raw_delay, (int, float)) and raw_delay > 0 else None
    quote_source = fixture_meta.get("quote_source")

    result = verifier.verify_delivery_against_project(
        observation_id=observation_id,
        thread_id=thread_id,
        project_data=project_data,
        ocr_evidence=pipeline_out["ocr_evidence"],
        qty_readings=list(pipeline_out.get("qty_readings") or []),
        ocr_mean_conf=float(pipeline_out.get("ocr_mean_conf", 0.0)),
        ocr_citations=list(pipeline_out.get("ocr_citations") or []),
        vlm_evidence=pipeline_out.get("vlm_evidence"),
        observed_bay=receiving_bay,
        shockwatch_triggered=bool(pipeline_out.get("shockwatch_triggered", False)),
        faces_redacted=int(pipeline_out.get("faces_redacted", 0)),
        privacy_blocked=bool(pipeline_out.get("privacy_blocked", False)),
        qr_decoded=bool(pipeline_out.get("qr_decoded", False)),
        mode_used=str(pipeline_out.get("mode_used", mode)),
        latency_ms=float(pipeline_out.get("latency_ms", 0.0)),
        estimated_cost_usd=float(pipeline_out.get("estimated_cost_usd", 0.0)),
        redacted_image_id=redacted_image_id,
        dated_quote_delay_days=dated_quote_delay_days,
        quote_source=quote_source,
        fallback_reason=pipeline_out.get("fallback_reason"),
    )

    if result.needs_human:
        exposure = result.cascade.financial_exposure_usd if result.cascade else 0.0
        rec_action = result.recommended_action or _default_recommended_action(result.verdict)
        summary = (
            f"{doc_id}: {result.verdict} on {result.po_id or 'unknown PO'} "
            f"({result.material_id or 'unmatched material'}), conf={result.confidence:.2f}"
        )
        pause_for_human_gate(
            thread_id=result.thread_id,
            project_id=result.project_id,
            po_id=result.po_id,
            material_id=result.material_id,
            verdict=result.verdict,
            confidence=result.confidence,
            financial_exposure_usd=exposure,
            recommended_action=rec_action,
            summary=summary,
            source_kind="gate_photo",
            context_payload={
                "observation_id": result.observation_id,
                "artifact_id": doc_id,
                "receiving_bay": receiving_bay,
                "redacted_image_id": result.redacted_image_id,
                "shockwatch_triggered": result.shockwatch_triggered,
                "faces_redacted": result.faces_redacted,
            },
        )

    audit_db.save_verification_result(
        observation_id=result.observation_id,
        thread_id=result.thread_id,
        project_id=result.project_id,
        kind="photo",
        verdict=result.verdict,
        payload=result.model_dump(),
    )
    return result


def run_verify_audio(
    artifact_id: Optional[str] = None,
    zone_id: str = "Zone-GenYard",
    synthetic_speaker_role: str = "ROLE-SUPT-01",
    mode: Literal["hybrid", "offline"] = "offline",
    project_id: Optional[str] = None,
    *,
    file_bytes: bytes | None = None,
    filename: str | None = None,
) -> SiteWalkResult:
    """Shared site-walk audio extraction + CPM cascade service."""
    audit_db.init_db()
    transcript_json_path: str | None = None
    if file_bytes is not None:
        doc_id, audio_path = _save_upload_artifact(file_bytes, filename, kind="audio")
        fixture_meta: dict[str, Any] = {}
    elif artifact_id:
        doc_id = artifact_id
        audio_path, fixture_meta = _resolve_artifact_and_meta(artifact_id, expected_kind="audio")
        transcript_name = fixture_meta.get("transcript_filename")
        if transcript_name:
            candidate = (audit_db.FIXTURES_DIR / str(transcript_name)).resolve()
            if candidate.is_relative_to(audit_db.FIXTURES_DIR.resolve()) and candidate.exists():
                transcript_json_path = str(candidate)
    else:
        raise ValueError("Either artifact_id/fixture_id or an uploaded file is required")

    if transcript_json_path is None:
        sibling = audio_path.with_name(f"{audio_path.stem}_transcript.json")
        if sibling.exists():
            transcript_json_path = str(sibling)

    effective_project_id = project_id or str(fixture_meta.get("project_id") or "indus_dc1")
    if project_id == "indus_dc1" and fixture_meta.get("project_id"):
        effective_project_id = str(fixture_meta["project_id"])

    project_data = data_loader.load_project(effective_project_id)
    decisions, citations, mode_used, latency_ms, estimated_cost_usd = extractors.extract_sitewalk_audio(
        str(audio_path),
        transcript_json_path,
        zone_id=zone_id,
        speaker_role=synthetic_speaker_role,
        mode=mode,
        document_id=doc_id,
    )

    thread_id = f"THR-{doc_id}-{uuid.uuid4().hex[:8].upper()}"
    result = verifier.verify_sitewalk_decisions(
        thread_id=thread_id,
        project_data=project_data,
        decisions=decisions,
        citations=citations,
        mode_used=mode_used,
        latency_ms=latency_ms,
        estimated_cost_usd=estimated_cost_usd,
    )

    if result.needs_human:
        primary_decision = result.decisions[0] if result.decisions else None
        total_exposure = max(
            (c.financial_exposure_usd for c in result.cascades),
            default=0.0,
        )
        summary = (
            primary_decision.quote
            if primary_decision is not None
            else f"Site-walk decision extracted from {doc_id} ({zone_id})"
        )
        pause_for_human_gate(
            thread_id=result.thread_id,
            project_id=result.project_id,
            po_id=primary_decision.target_po if primary_decision else None,
            material_id=primary_decision.material_id if primary_decision else None,
            verdict="REVIEW",
            confidence=result.confidence,
            financial_exposure_usd=total_exposure,
            recommended_action="RFI_DRAFTED",
            summary=summary,
            source_kind="sitewalk_audio",
            context_payload={
                "artifact_id": doc_id,
                "zone_id": zone_id,
                "synthetic_speaker_role": synthetic_speaker_role,
                "decisions": [d.model_dump() for d in result.decisions],
            },
        )

    audit_db.save_verification_result(
        observation_id=f"AUD-{uuid.uuid4().hex[:10].upper()}",
        thread_id=result.thread_id,
        project_id=result.project_id,
        kind="audio",
        verdict="REVIEW",
        payload=result.model_dump(),
    )
    return result


def run_simulate_cascade(
    material_id: str,
    extra_delay_days: int,
    daily_delay_cost_usd: float = 180000.0,
    project_id: str = "indus_dc1",
) -> CascadeResult:
    """Read-only deterministic CPM cascade simulation."""
    project_data = data_loader.load_project(project_id)
    assumption_source = str(
        project_data.get("assumption_source")
        or f"Synthetic demo assumption: ${daily_delay_cost_usd:,.0f}/day"
    )
    return cpm_engine.simulate_cascade(
        project_data["activities"],
        project_data["materials"],
        material_id=material_id,
        extra_delay_days=extra_delay_days,
        daily_delay_cost_usd=daily_delay_cost_usd,
        assumption_source=assumption_source,
    )


def run_risk_radar(
    project_id: str = "indus_dc1",
    top_k: int = 8,
) -> RiskRadarResponse:
    """Compute Breaking-Point Risk Radar ranking across project materials."""
    project_data = data_loader.load_project(project_id)
    baseline_handover_day, _, _ = cpm_engine.build_baseline_bars(
        project_data["activities"],
        project_data["materials"],
    )
    items = cpm_engine.compute_risk_radar(
        project_data["activities"],
        project_data["materials"],
        top_k=top_k,
    )
    return RiskRadarResponse(
        project_id=project_id,
        baseline_handover_day=baseline_handover_day,
        items=items,
    )


def run_inspect_pdf(
    artifact_id: Optional[str] = None,
    *,
    file_bytes: bytes | None = None,
    filename: str | None = None,
) -> PdfInspectResult:
    """Inspect a registered or uploaded PDF and quarantine hidden prompt injections."""
    audit_db.init_db()
    if file_bytes is not None:
        doc_id, pdf_path = _save_upload_artifact(file_bytes, filename, kind="pdf")
    elif artifact_id:
        doc_id = artifact_id
        pdf_path, _ = _resolve_artifact_and_meta(artifact_id, expected_kind="pdf")
    else:
        raise ValueError("Either artifact_id/fixture_id or an uploaded PDF file is required")

    result = privacy.inspect_pdf_with_quarantine(str(pdf_path))
    if artifact_id and result.document != doc_id:
        result = result.model_copy(update={"document": doc_id})
    return result
