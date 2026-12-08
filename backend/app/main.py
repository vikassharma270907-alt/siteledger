"""FastAPI application mounting SiteLedger REST API and MCP v2.3+ Streamable HTTP endpoint."""

from __future__ import annotations

import json
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app import audit_db, catch_by, cpm_engine, data_loader, extractors, privacy, workflow
from app.mcp_server import mcp, mcp_asgi
from app.models import (
    ApprovalResult,
    AuditTrailResponse,
    CascadeResult,
    CatchByPlanResponse,
    DeliveryVerificationResult,
    FixtureSummary,
    PdfInspectResult,
    PendingApprovalItem,
    RiskRadarResponse,
    SiteWalkResult,
)


class SimulateCascadeRequest(BaseModel):
    project_id: str = "indus_dc1"
    material_id: str
    extra_delay_days: int = Field(ge=0)
    daily_delay_cost_usd: float = 180000.0


class ApproveRequest(BaseModel):
    thread_id: str
    decision: Literal["approve", "edit", "reject"]
    notes: str = ""


@asynccontextmanager
async def lifespan(app: FastAPI):
    audit_db.init_db()
    async with mcp.session_manager.run():
        yield


app = FastAPI(
    title="SiteLedger API",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["*"],
    expose_headers=["Mcp-Session-Id"],
)

app.mount("/mcp", mcp_asgi)


async def _parse_json_or_form(request: Request) -> tuple[dict[str, Any], bytes | None, str | None]:
    """Parse either JSON body or multipart/urlencoded form data including optional UploadFile."""
    content_type = (request.headers.get("content-type") or "").lower()
    if "application/json" in content_type:
        try:
            body = await request.json()
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid JSON payload: {exc}") from exc
        if not isinstance(body, dict):
            raise HTTPException(status_code=400, detail="JSON body must be an object")
        return body, None, None

    if "multipart/form-data" in content_type or "application/x-www-form-urlencoded" in content_type:
        form = await request.form()
        fields: dict[str, Any] = {}
        file_bytes: bytes | None = None
        filename: str | None = None
        for key, value in form.multi_items():
            if hasattr(value, "read"):
                raw_bytes = await value.read()
                if raw_bytes:
                    file_bytes = raw_bytes
                    filename = getattr(value, "filename", None)
            else:
                fields[key] = value
        return fields, file_bytes, filename

    raw = await request.body()
    if not raw:
        return {}, None, None
    try:
        parsed = json.loads(raw.decode("utf-8"))
        if isinstance(parsed, dict):
            return parsed, None, None
    except Exception:
        pass
    raise HTTPException(status_code=400, detail="Unsupported request content type")


@app.get("/api/health")
def get_health() -> dict[str, Any]:
    """Return runtime capability, privacy detector, and baseline handover status."""
    project_data = data_loader.load_project("indus_dc1")
    baseline_handover_day, _, _ = cpm_engine.build_baseline_bars(
        project_data["activities"],
        project_data["materials"],
    )
    return {
        "status": "ok",
        "schema_version": "1.0",
        "synthetic": True,
        "yunet_available": privacy.is_yunet_available(),
        "rapidocr_available": extractors.is_rapidocr_available(),
        "gemini_key_present": bool(os.environ.get("GEMINI_API_KEY", "").strip()),
        "baseline_handover_day": baseline_handover_day,
    }


@app.get("/api/baseline")
def get_baseline(project_id: str = Query(default="indus_dc1")) -> dict[str, Any]:
    """Return immutable baseline schedule, materials, critical path, and risk radar."""
    try:
        project_data = data_loader.load_project(project_id)
    except (FileNotFoundError, KeyError, ValueError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    baseline_handover_day, critical_path, activities = cpm_engine.build_baseline_bars(
        project_data["activities"],
        project_data["materials"],
    )
    risk_radar = cpm_engine.compute_risk_radar(
        project_data["activities"],
        project_data["materials"],
        top_k=8,
    )
    return {
        "schema_version": "1.0",
        "synthetic": True,
        "project_id": project_data.get("project_id", project_id),
        "project_name": project_data.get("project_name", project_id),
        "activities": [bar.model_dump() for bar in activities],
        "materials": project_data["materials"],
        "critical_path": critical_path,
        "baseline_handover_day": baseline_handover_day,
        "daily_delay_cost_usd": float(project_data.get("daily_delay_cost_usd", 180000.0)),
        "assumption_source": str(project_data.get("assumption_source", "")),
        "risk_radar": [item.model_dump() for item in risk_radar],
    }


@app.get("/api/fixtures")
def get_fixtures() -> dict[str, list[FixtureSummary]]:
    """List all registered synthetic photo, audio, and PDF fixtures."""
    audit_db.init_db()
    catalog = data_loader.load_fixture_catalog()
    items: list[FixtureSummary] = []
    for fid, meta in catalog.items():
        kind = str(meta.get("kind") or "photo")
        if kind not in ("photo", "audio", "pdf"):
            continue
        items.append(
            FixtureSummary(
                fixture_id=str(meta.get("fixture_id") or fid),
                kind=kind,  # type: ignore[arg-type]
                title=str(meta.get("title") or fid),
                description=str(meta.get("description") or ""),
                default_bay=str(meta.get("default_bay") or "Bay A"),
                material_id=meta.get("material_id"),
                expected_verdict=meta.get("expected_verdict"),
                media_id=str(meta.get("media_id") or fid),
            )
        )
    return {"items": items}


@app.post("/api/verify-photo", response_model=DeliveryVerificationResult)
async def post_verify_photo(request: Request) -> DeliveryVerificationResult:
    """Verify either an uploaded image file or a registered fixture_id."""
    fields, file_bytes, filename = await _parse_json_or_form(request)
    fixture_id = fields.get("fixture_id") or fields.get("artifact_id")
    receiving_bay = str(fields.get("receiving_bay") or "Bay A")
    mode = str(fields.get("mode") or "offline")
    if mode not in ("hybrid", "offline"):
        raise HTTPException(status_code=400, detail=f"Invalid mode: {mode}")
    project_id = fields.get("project_id")
    if project_id is not None:
        project_id = str(project_id)

    try:
        return workflow.run_verify_photo(
            artifact_id=str(fixture_id) if fixture_id else None,
            receiving_bay=receiving_bay,
            mode=mode,  # type: ignore[arg-type]
            project_id=project_id,
            file_bytes=file_bytes,
            filename=filename,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/verify-audio", response_model=SiteWalkResult)
async def post_verify_audio(request: Request) -> SiteWalkResult:
    """Verify either an uploaded audio file or a registered audio fixture_id."""
    fields, file_bytes, filename = await _parse_json_or_form(request)
    fixture_id = fields.get("fixture_id") or fields.get("artifact_id")
    zone_id = str(fields.get("zone_id") or "Zone-GenYard")
    speaker_role = str(fields.get("synthetic_speaker_role") or "ROLE-SUPT-01")
    mode = str(fields.get("mode") or "offline")
    if mode not in ("hybrid", "offline"):
        raise HTTPException(status_code=400, detail=f"Invalid mode: {mode}")
    project_id = fields.get("project_id")
    if project_id is not None:
        project_id = str(project_id)

    try:
        return workflow.run_verify_audio(
            artifact_id=str(fixture_id) if fixture_id else None,
            zone_id=zone_id,
            synthetic_speaker_role=speaker_role,
            mode=mode,  # type: ignore[arg-type]
            project_id=project_id,
            file_bytes=file_bytes,
            filename=filename,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/simulate-cascade", response_model=CascadeResult)
def post_simulate_cascade(payload: SimulateCascadeRequest) -> CascadeResult:
    """Run deterministic CPM cascade simulation without modifying baseline data."""
    try:
        return workflow.run_simulate_cascade(
            material_id=payload.material_id,
            extra_delay_days=payload.extra_delay_days,
            daily_delay_cost_usd=payload.daily_delay_cost_usd,
            project_id=payload.project_id,
        )
    except (FileNotFoundError, KeyError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/risk-radar", response_model=RiskRadarResponse)
def get_risk_radar(
    project_id: str = Query(default="indus_dc1"),
    top_k: int = Query(default=8, ge=1, le=50),
) -> RiskRadarResponse:
    """Return binary-search Breaking-Point Risk Radar for a project."""
    try:
        return workflow.run_risk_radar(project_id=project_id, top_k=top_k)
    except (FileNotFoundError, KeyError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/catch-by", response_model=CatchByPlanResponse)
def get_catch_by(
    project_id: str = Query(default="indus_dc1"),
    as_of_day: int | None = Query(default=None, ge=0, le=3650),
) -> CatchByPlanResponse:
    """Return each material's catch-by date: the last day a problem can be found without moving handover."""
    try:
        return catch_by.run_catch_by_plan(project_id=project_id, as_of_day=as_of_day)
    except (FileNotFoundError, KeyError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/approvals")
def get_approvals() -> dict[str, list[PendingApprovalItem]]:
    """List paused and decided LangGraph approval checkpoints."""
    audit_db.init_db()
    return {"items": audit_db.list_pending_approvals()}


@app.post("/api/approve", response_model=ApprovalResult)
def post_approve(payload: ApproveRequest) -> ApprovalResult:
    """Resume a paused LangGraph checkpoint and commit local audit log entry."""
    try:
        return workflow.resume_approval(
            thread_id=payload.thread_id,
            decision=payload.decision,
            notes=payload.notes,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.get("/api/audit-trail", response_model=AuditTrailResponse)
def get_audit_trail() -> AuditTrailResponse:
    """Return full SHA-256 hash-chained audit ledger with chain integrity check."""
    audit_db.init_db()
    chain_verified, entries = audit_db.verify_audit_chain()
    return AuditTrailResponse(
        chain_verified=chain_verified,
        entry_count=len(entries),
        entries=entries,
    )


@app.post("/api/inspect-pdf", response_model=PdfInspectResult)
async def post_inspect_pdf(request: Request) -> PdfInspectResult:
    """Inspect a PDF for white-on-white, micro-font, or regex prompt injections."""
    fields, file_bytes, filename = await _parse_json_or_form(request)
    fixture_id = fields.get("fixture_id") or fields.get("artifact_id")
    try:
        return workflow.run_inspect_pdf(
            artifact_id=str(fixture_id) if fixture_id else None,
            file_bytes=file_bytes,
            filename=filename,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/media/{media_id}")
def get_media(media_id: str) -> FileResponse:
    """Serve registered fixture, uploaded, or redacted media by opaque ID only."""
    record = audit_db.get_media_record(media_id)
    if record is None:
        raise HTTPException(status_code=404, detail=f"Unknown media_id: {media_id}")
    media_path = Path(record["path"])
    if not media_path.exists() or not media_path.is_file():
        raise HTTPException(status_code=404, detail=f"Media file missing for {media_id}")
    return FileResponse(path=str(media_path), media_type=record["mime_type"])


WEB_DIR = Path(os.environ.get("SITELEDGER_WEB_DIR") or Path(__file__).resolve().parent.parent / "web")


def mount_operator_ui(target: FastAPI, web_dir: Path) -> bool:
    """Serve the prebuilt operator cockpit from ``web_dir`` on the same origin as the API.

    Only ``/``, ``/assets/*`` and the top-level files of the build are routed, so ``/api/*`` and
    ``/mcp`` keep their own handlers (including the ``/mcp`` -> ``/mcp/`` redirect).
    """
    index_file = web_dir / "index.html"
    if not index_file.is_file():
        return False

    def serve(path: Path):
        def endpoint() -> FileResponse:
            return FileResponse(path)

        return endpoint

    assets_dir = web_dir / "assets"
    if assets_dir.is_dir():
        target.mount("/assets", StaticFiles(directory=assets_dir), name="operator-ui-assets")
    target.add_api_route("/", serve(index_file), methods=["GET"], include_in_schema=False)
    for item in sorted(web_dir.iterdir()):
        if item.is_file() and item.name != "index.html":
            target.add_api_route(f"/{item.name}", serve(item), methods=["GET"], include_in_schema=False)
    return True


mount_operator_ui(app, WEB_DIR)
