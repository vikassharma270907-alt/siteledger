"""Standalone Amber MCP Client demo exercising SiteLedger via MCP Python SDK v2.3+.

Connects using `async with Client(mcp) as client:` against `app.mcp_server.mcp`
(never calling Python tool functions directly) and uses isolated temporary SQLite DBs
so repeated runs remain clean and deterministic.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any

from mcp import Client

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


def _print_step(title: str, structured: dict[str, Any] | None, *, include_citations: bool = True) -> None:
    print("=" * 84)
    print(f"MCP TOOL CALL: {title}")
    print("=" * 84)
    if structured is None:
        print("(no structured_content returned)")
        return
    print(json.dumps(structured, indent=2))
    if include_citations and "citations" in structured:
        print("\nCitations:")
        for idx, cite in enumerate(structured["citations"], start=1):
            print(f"  [{idx}] ({cite.get('kind')}) doc={cite.get('document')} quote={cite.get('quote')!r} bbox={cite.get('bbox')}")
    print()


async def run_demo() -> int:
    """Run the 4-step Amber MCP client stand-in workflow inside isolated temp DBs."""
    prev_db = os.environ.get("SITELEDGER_DB_PATH")
    prev_ckpt = os.environ.get("SITELEDGER_CHECKPOINT_DB")
    prev_approver = os.environ.get("SITELEDGER_APPROVER_ID")
    prev_temp = os.environ.get("SITELEDGER_TEMP_DIR")

    with tempfile.TemporaryDirectory(prefix="siteledger_amber_demo_") as tmp_dir:
        tmp_path = Path(tmp_dir)
        os.environ["SITELEDGER_DB_PATH"] = str(tmp_path / "demo_siteledger.db")
        os.environ["SITELEDGER_CHECKPOINT_DB"] = str(tmp_path / "demo_checkpoints.db")
        os.environ["SITELEDGER_APPROVER_ID"] = "SUPT-INDUS-01"
        # Redacted images and uploads also stay out of backend/data.
        os.environ["SITELEDGER_TEMP_DIR"] = str(tmp_path / "media")

        try:
            from app import audit_db
            from app.mcp_server import mcp

            audit_db.init_db()

            async with Client(mcp) as client:
                tools_resp = await client.list_tools()
                tool_names = [t.name for t in tools_resp.tools]
                print(f"Connected to MCP server 'SiteLedger' via mcp.Client; discovered tools: {tool_names}\n")

                # 1. verify_delivery_photo(FIX-02)
                verify_res = await client.call_tool(
                    "verify_delivery_photo",
                    {
                        "artifact_id": "FIX-02",
                        "receiving_bay": "Bay A",
                        "mode": "offline",
                    },
                )
                if verify_res.is_error or not verify_res.structured_content:
                    print(f"ERROR in verify_delivery_photo: {verify_res.content}")
                    return 1
                _print_step(
                    'verify_delivery_photo(artifact_id="FIX-02", receiving_bay="Bay A", mode="offline")',
                    verify_res.structured_content,
                    include_citations=True,
                )
                thread_id = verify_res.structured_content["thread_id"]

                # 2. simulate_delay_cascade(MAT-MVSWG, +14d)
                cascade_res = await client.call_tool(
                    "simulate_delay_cascade",
                    {
                        "material_id": "MAT-MVSWG",
                        "extra_delay_days": 14,
                        "daily_delay_cost_usd": 180000.0,
                    },
                )
                if cascade_res.is_error or not cascade_res.structured_content:
                    print(f"ERROR in simulate_delay_cascade: {cascade_res.content}")
                    return 1
                _print_step(
                    'simulate_delay_cascade(material_id="MAT-MVSWG", extra_delay_days=14, daily_delay_cost_usd=180000.0)',
                    cascade_res.structured_content,
                    include_citations=False,
                )

                # 3. get_risk_radar(indus_dc1, top_k=5)
                radar_res = await client.call_tool(
                    "get_risk_radar",
                    {
                        "project_id": "indus_dc1",
                        "top_k": 5,
                    },
                )
                if radar_res.is_error or not radar_res.structured_content:
                    print(f"ERROR in get_risk_radar: {radar_res.content}")
                    return 1
                _print_step(
                    'get_risk_radar(project_id="indus_dc1", top_k=5)',
                    radar_res.structured_content,
                    include_citations=False,
                )

                # 4. approve_escalation_action(thread_id, decision="approve")
                approve_res = await client.call_tool(
                    "approve_escalation_action",
                    {
                        "thread_id": thread_id,
                        "decision": "approve",
                        "notes": "Amber MCP demo quarantine NCR",
                    },
                )
                if approve_res.is_error or not approve_res.structured_content:
                    print(f"ERROR in approve_escalation_action: {approve_res.content}")
                    return 1
                _print_step(
                    f'approve_escalation_action(thread_id="{thread_id}", decision="approve", notes="Amber MCP demo quarantine NCR")',
                    approve_res.structured_content,
                    include_citations=False,
                )

            return 0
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


if __name__ == "__main__":
    raise SystemExit(asyncio.run(run_demo()))
