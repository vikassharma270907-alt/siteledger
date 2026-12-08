"""End-to-end tests for MCP Python SDK v2.3+ client and FastAPI REST + mounted /mcp endpoints."""

from __future__ import annotations

from fastapi.testclient import TestClient
from mcp import Client
import pytest

from conftest import FIXTURES_DIR


@pytest.mark.anyio
async def test_mcp_client_lists_all_5_tools_with_output_schemas() -> None:
    """MCP Client must discover all 5 tools with non-null output_schema (never direct Python calls)."""
    from app.mcp_server import mcp

    async with Client(mcp) as client:
        result = await client.list_tools()
        tools = {t.name: t for t in result.tools}
        expected = {
            "verify_delivery_photo",
            "extract_sitewalk_decisions",
            "simulate_delay_cascade",
            "get_risk_radar",
            "approve_escalation_action",
        }
        assert expected.issubset(set(tools.keys()))
        for name in expected:
            assert tools[name].output_schema is not None, f"Missing outputSchema on MCP tool {name}"


@pytest.mark.anyio
async def test_mcp_client_verify_delivery_photo_and_approve_roundtrip() -> None:
    """MCP Client roundtrip: verify_delivery_photo(FIX-02) -> approve_escalation_action."""
    from app.mcp_server import mcp
    from app.models import ApprovalResult, DeliveryVerificationResult

    async with Client(mcp) as client:
        res = await client.call_tool(
            "verify_delivery_photo",
            {
                "artifact_id": "FIX-02",
                "receiving_bay": "Bay A",
                "mode": "offline",
                "project_id": "indus_dc1",
            },
        )
        assert not res.is_error
        assert res.structured_content is not None
        parsed = DeliveryVerificationResult.model_validate(res.structured_content)
        assert parsed.verdict == "HOLD"
        assert parsed.needs_human is True
        assert parsed.faces_redacted >= 1
        assert parsed.estimated_cost_usd == 0.0

        app_res = await client.call_tool(
            "approve_escalation_action",
            {
                "thread_id": parsed.thread_id,
                "decision": "approve",
                "notes": "Approved via MCP Client E2E test",
            },
        )
        assert not app_res.is_error
        assert app_res.structured_content is not None
        approved = ApprovalResult.model_validate(app_res.structured_content)
        assert approved.action_executed == "NCR_ISSUED"
        assert approved.approver_id == "SUPT-INDUS-01"


@pytest.mark.anyio
async def test_mcp_client_extract_sitewalk_decisions() -> None:
    """MCP Client extract_sitewalk_decisions(FIX-09) returns Pydantic-valid SiteWalkResult."""
    from app.mcp_server import mcp
    from app.models import SiteWalkResult

    async with Client(mcp) as client:
        res = await client.call_tool(
            "extract_sitewalk_decisions",
            {
                "artifact_id": "FIX-09",
                "zone_id": "Zone-GenYard",
                "synthetic_speaker_role": "ROLE-SUPT-01",
                "mode": "offline",
                "project_id": "indus_dc1",
            },
        )
        assert not res.is_error
        assert res.structured_content is not None
        parsed = SiteWalkResult.model_validate(res.structured_content)
        assert parsed.needs_human is True
        assert parsed.estimated_cost_usd == 0.0
        assert len(parsed.cascades) >= 1
        assert parsed.cascades[0].financial_exposure_usd == pytest.approx(1_080_000.0)


@pytest.mark.anyio
async def test_mcp_client_simulate_delay_cascade_and_risk_radar() -> None:
    """MCP Client simulate_delay_cascade and get_risk_radar return valid structured outputs."""
    from app.mcp_server import mcp
    from app.models import CascadeResult, RiskRadarResponse

    async with Client(mcp) as client:
        c_res = await client.call_tool(
            "simulate_delay_cascade",
            {
                "material_id": "MAT-MVSWG",
                "extra_delay_days": 14,
                "daily_delay_cost_usd": 180000.0,
                "project_id": "indus_dc1",
            },
        )
        assert not c_res.is_error
        cascade = CascadeResult.model_validate(c_res.structured_content)
        assert cascade.new_handover_day == 126
        assert cascade.net_savings_usd == pytest.approx(324_000.0)

        r_res = await client.call_tool(
            "get_risk_radar",
            {"project_id": "indus_dc1", "top_k": 8},
        )
        assert not r_res.is_error
        radar = RiskRadarResponse.model_validate(r_res.structured_content)
        assert radar.baseline_handover_day == 124
        assert radar.items[0].material_id == "MAT-UPS"
        assert radar.items[0].risk_score == pytest.approx(5.33)


@pytest.mark.anyio
async def test_mcp_client_rejects_path_traversal_opaque_id() -> None:
    """MCP tool must reject raw filesystem paths / traversal in artifact_id."""
    from app.mcp_server import mcp

    async with Client(mcp) as client:
        res = await client.call_tool(
            "verify_delivery_photo",
            {"artifact_id": "../../etc/passwd", "receiving_bay": "Bay A", "mode": "offline"},
        )
        assert res.is_error is True


def test_rest_health_baseline_and_fixtures(api_client: TestClient) -> None:
    """REST GET /api/health, /api/baseline, and /api/fixtures."""
    h = api_client.get("/api/health")
    assert h.status_code == 200
    hd = h.json()
    assert hd["status"] == "ok"
    assert hd["schema_version"] == "1.0"
    assert hd["synthetic"] is True
    assert hd["yunet_available"] is True
    assert hd["rapidocr_available"] is True
    assert hd["baseline_handover_day"] == 124

    b = api_client.get("/api/baseline?project_id=indus_dc1")
    assert b.status_code == 200
    bd = b.json()
    assert bd["baseline_handover_day"] == 124
    assert len(bd["activities"]) == 12
    assert bd["critical_path"] == ["A01", "A03", "A07", "A08", "A10", "A11", "A12"]

    f = api_client.get("/api/fixtures")
    assert f.status_code == 200
    ids = {item["fixture_id"] for item in f.json()["items"]}
    assert {"FIX-01", "FIX-02", "FIX-09", "FIX-10", "SPEC-POISON"}.issubset(ids)


def test_rest_verify_photo_json_and_multipart_upload(api_client: TestClient) -> None:
    """REST POST /api/verify-photo supports both fixture_id payload and multipart file upload."""
    from app.models import DeliveryVerificationResult

    r_json = api_client.post(
        "/api/verify-photo",
        json={"fixture_id": "FIX-02", "receiving_bay": "Bay A", "mode": "offline", "project_id": "indus_dc1"},
    )
    assert r_json.status_code == 200
    v2 = DeliveryVerificationResult.model_validate(r_json.json())
    assert v2.verdict == "HOLD"
    assert v2.faces_redacted >= 1
    assert v2.redacted_image_id is not None
    red_media = api_client.get(f"/api/media/{v2.redacted_image_id}")
    assert red_media.status_code == 200
    assert red_media.headers["content-type"].startswith("image/png")

    png_bytes = (FIXTURES_DIR / "FIX-01.png").read_bytes()
    r_file = api_client.post(
        "/api/verify-photo",
        files={"file": ("upload_fix01.png", png_bytes, "image/png")},
        data={"receiving_bay": "Bay A", "mode": "offline", "project_id": "indus_dc1"},
    )
    assert r_file.status_code == 200
    v1 = DeliveryVerificationResult.model_validate(r_file.json())
    assert v1.verdict == "MATCH"


def test_rest_verify_audio_cascade_and_risk_radar(api_client: TestClient) -> None:
    """REST POST /api/verify-audio, POST /api/simulate-cascade, and GET /api/risk-radar."""
    from app.models import CascadeResult, RiskRadarResponse, SiteWalkResult

    ra = api_client.post(
        "/api/verify-audio",
        json={
            "fixture_id": "FIX-09",
            "zone_id": "Zone-GenYard",
            "synthetic_speaker_role": "ROLE-SUPT-01",
            "mode": "offline",
            "project_id": "indus_dc1",
        },
    )
    assert ra.status_code == 200
    sw = SiteWalkResult.model_validate(ra.json())
    assert sw.needs_human is True

    rc = api_client.post(
        "/api/simulate-cascade",
        json={
            "project_id": "indus_dc1",
            "material_id": "MAT-BUSWAY",
            "extra_delay_days": 6,
            "daily_delay_cost_usd": 180000.0,
        },
    )
    assert rc.status_code == 200
    casc = CascadeResult.model_validate(rc.json())
    assert casc.net_savings_usd == pytest.approx(347_000.0)

    rr = api_client.get("/api/risk-radar?project_id=indus_dc1&top_k=8")
    assert rr.status_code == 200
    radar = RiskRadarResponse.model_validate(rr.json())
    assert len(radar.items) == 8


def test_rest_approvals_approve_and_audit_trail(api_client: TestClient) -> None:
    """REST /api/approvals, /api/approve, and /api/audit-trail end-to-end flow."""
    from app.models import ApprovalResult, AuditTrailResponse

    vp = api_client.post(
        "/api/verify-photo",
        json={"fixture_id": "FIX-10", "receiving_bay": "Bay A", "mode": "offline", "project_id": "indus_dc1"},
    )
    assert vp.status_code == 200
    thread_id = vp.json()["thread_id"]

    pending = api_client.get("/api/approvals")
    assert pending.status_code == 200
    assert any(item["thread_id"] == thread_id for item in pending.json()["items"])

    ap = api_client.post(
        "/api/approve",
        json={"thread_id": thread_id, "decision": "approve", "notes": "ShockWatch triggered hold"},
    )
    assert ap.status_code == 200
    app_res = ApprovalResult.model_validate(ap.json())
    assert app_res.action_executed == "NCR_ISSUED"

    tr = api_client.get("/api/audit-trail")
    assert tr.status_code == 200
    trail = AuditTrailResponse.model_validate(tr.json())
    assert trail.chain_verified is True
    assert trail.entry_count >= 1


def test_rest_inspect_pdf_and_media_lookup_and_404(api_client: TestClient) -> None:
    """REST POST /api/inspect-pdf and GET /api/media/{media_id} (200 & 404)."""
    from app.models import PdfInspectResult

    rp = api_client.post("/api/inspect-pdf", json={"fixture_id": "SPEC-POISON"})
    assert rp.status_code == 200
    pdf_res = PdfInspectResult.model_validate(rp.json())
    assert pdf_res.injection_detected is True

    pdf_bytes = (FIXTURES_DIR / "csi_26_13_00_mvswg.pdf").read_bytes()
    rp_file = api_client.post(
        "/api/inspect-pdf",
        files={"file": ("clean_submittal.pdf", pdf_bytes, "application/pdf")},
    )
    assert rp_file.status_code == 200
    assert PdfInspectResult.model_validate(rp_file.json()).injection_detected is False

    rm = api_client.get("/api/media/FIX-01")
    assert rm.status_code == 200
    assert len(rm.content) > 100

    r404 = api_client.get("/api/media/UNKNOWN-MEDIA-999")
    assert r404.status_code == 404


def test_mounted_mcp_cors_expose_mcp_session_id_and_http_initialize(api_client: TestClient) -> None:
    """Mounted /mcp endpoint must expose Mcp-Session-Id via CORS and answer Streamable HTTP initialize."""
    opt = api_client.options(
        "/mcp/",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type,mcp-session-id",
        },
    )
    assert opt.status_code in (200, 204)
    assert "access-control-allow-origin" in {k.lower() for k in opt.headers.keys()}
    assert "POST" in opt.headers.get("access-control-allow-methods", "")

    init_resp = api_client.post(
        "/mcp/",
        headers={
            "Origin": "http://localhost:5173",
            "Accept": "application/json, text/event-stream",
            "Content-Type": "application/json",
        },
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "pytest-e2e", "version": "1.0"},
            },
        },
    )
    assert init_resp.status_code == 200
    expose_post = init_resp.headers.get("access-control-expose-headers", "")
    assert "mcp-session-id" in expose_post.lower()
    assert "mcp-session-id" in {k.lower() for k in init_resp.headers.keys()}
