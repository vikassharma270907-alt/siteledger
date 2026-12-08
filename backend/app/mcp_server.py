"""Official MCP Python SDK v2.3+ server exposing SiteLedger tools."""

import os
from collections.abc import Mapping
from typing import Literal

from mcp.server import MCPServer
from mcp.server.transport_security import TransportSecuritySettings

from app import audit_db, catch_by, workflow
from app.models import (
    ApprovalResult,
    CascadeResult,
    CatchByPlanResponse,
    DeliveryVerificationResult,
    RiskRadarResponse,
    SiteWalkResult,
)

mcp = MCPServer("SiteLedger")


@mcp.tool(
    name="verify_delivery_photo",
    description=(
        "Verify a registered gate delivery photo (by opaque artifact_id) against CSI submittals, "
        "POs, and CPM schedule; pauses at LangGraph interrupt() when human review is required."
    ),
)
def verify_delivery_photo(
    artifact_id: str,
    receiving_bay: str = "Bay A",
    mode: Literal["hybrid", "offline"] = "offline",
    project_id: str = "indus_dc1",
) -> DeliveryVerificationResult:
    audit_db.init_db()
    return workflow.run_verify_photo(
        artifact_id=artifact_id,
        receiving_bay=receiving_bay,
        mode=mode,
        project_id=project_id,
    )


@mcp.tool(
    name="extract_sitewalk_decisions",
    description=(
        "Extract timestamped superintendent site-walk conflicts from a registered audio artifact_id, "
        "compute CPM cascades, and pause at LangGraph interrupt() before drafting RFIs."
    ),
)
def extract_sitewalk_decisions(
    artifact_id: str,
    zone_id: str = "Zone-GenYard",
    synthetic_speaker_role: str = "ROLE-SUPT-01",
    mode: Literal["hybrid", "offline"] = "offline",
    project_id: str = "indus_dc1",
) -> SiteWalkResult:
    audit_db.init_db()
    return workflow.run_verify_audio(
        artifact_id=artifact_id,
        zone_id=zone_id,
        synthetic_speaker_role=synthetic_speaker_role,
        mode=mode,
        project_id=project_id,
    )


@mcp.tool(
    name="simulate_delay_cascade",
    description=(
        "Run read-only deterministic CPM forward/backward pass and recovery economics "
        "for a material delay without mutating the project baseline."
    ),
)
def simulate_delay_cascade(
    material_id: str,
    extra_delay_days: int,
    daily_delay_cost_usd: float = 180000.0,
    project_id: str = "indus_dc1",
) -> CascadeResult:
    return workflow.run_simulate_cascade(
        material_id=material_id,
        extra_delay_days=extra_delay_days,
        daily_delay_cost_usd=daily_delay_cost_usd,
        project_id=project_id,
    )


@mcp.tool(
    name="get_risk_radar",
    description=(
        "Compute Breaking-Point Risk Radar rankings using binary search over material delivery slips."
    ),
)
def get_risk_radar(
    project_id: str = "indus_dc1",
    top_k: int = 8,
) -> RiskRadarResponse:
    return workflow.run_risk_radar(project_id=project_id, top_k=top_k)


@mcp.tool(
    name="plan_catch_by_dates",
    description=(
        "Read-only catch-by dates: for each material, the last day a problem can be found and still be "
        "fixed without moving handover (latest start of the first activity that needs it minus the recorded "
        "fix time). Flags materials whose gate check on arrival is already too late, with citations."
    ),
)
def plan_catch_by_dates(
    project_id: str = "indus_dc1",
    as_of_day: int | None = None,
) -> CatchByPlanResponse:
    return catch_by.run_catch_by_plan(project_id=project_id, as_of_day=as_of_day)


@mcp.tool(
    name="approve_escalation_action",
    description=(
        "Resume a paused LangGraph approval checkpoint with Command(resume=...) and commit "
        "an idempotent SHA-256 hash-chained local advisory draft using server-derived approver identity."
    ),
)
def approve_escalation_action(
    thread_id: str,
    decision: Literal["approve", "reject", "edit"],
    notes: str = "",
) -> ApprovalResult:
    audit_db.init_db()
    return workflow.resume_approval(
        thread_id=thread_id,
        decision=decision,
        notes=notes,
    )


_LOCAL_HOSTS = ("127.0.0.1:*", "localhost:*", "[::1]:*", "testserver", "testserver:*")
_LOCAL_ORIGINS = (
    "http://127.0.0.1:*",
    "http://localhost:*",
    "http://[::1]:*",
    "http://testserver",
    "http://testserver:*",
)


def deployment_transport_allowlist(env: Mapping[str, str] | None = None) -> tuple[list[str], list[str]]:
    """Return the (allowed_hosts, allowed_origins) lists for DNS-rebinding protection.

    Local hosts are always allowed. A public deployment adds only its own hostname, taken from
    Render's RENDER_EXTERNAL_HOSTNAME or the comma-separated SITELEDGER_ALLOWED_HOSTS, so the
    protection stays on and arbitrary Host headers are still rejected with HTTP 421.
    """
    source = os.environ if env is None else env
    hosts = list(_LOCAL_HOSTS)
    origins = list(_LOCAL_ORIGINS)
    candidates = source.get("SITELEDGER_ALLOWED_HOSTS", "").split(",")
    candidates.append(source.get("RENDER_EXTERNAL_HOSTNAME", ""))
    for raw in candidates:
        host = raw.strip().lower().removeprefix("https://").removeprefix("http://").rstrip("/")
        if not host or host in hosts:
            continue
        hosts.append(host)
        origins.append(f"https://{host}")
    return hosts, origins


_allowed_hosts, _allowed_origins = deployment_transport_allowlist()

mcp_asgi = mcp.streamable_http_app(
    streamable_http_path="/",
    transport_security=TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=_allowed_hosts,
        allowed_origins=_allowed_origins,
    ),
)

if __name__ == "__main__":
    audit_db.init_db()
    mcp.run()
