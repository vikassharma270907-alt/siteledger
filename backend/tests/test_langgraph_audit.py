"""LangGraph SQLite checkpoint durability, Command(resume=...), idempotency, and SHA-256 chain tests."""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from conftest import clear_backend_caches


def test_interrupt_persists_across_simulated_restart_and_resumes(tmp_path: Path) -> None:
    """Paused interrupt() checkpoint persists in SQLite and resumes cleanly after simulated restart."""
    from app.audit_db import verify_audit_chain
    from app.workflow import _compiled_graph, resume_approval, run_verify_photo

    res = run_verify_photo(artifact_id="FIX-02", receiving_bay="Bay A", mode="offline", project_id="indus_dc1")
    assert res.needs_human is True
    thread_id = res.thread_id

    # Strictly zero audit commits prior to human resume (side effects downstream of interrupt())
    chain_ok, entries = verify_audit_chain()
    assert chain_ok is True
    assert len(entries) == 0

    # Simulate process restart: clear in-memory caches and inspect persisted SqliteSaver checkpoint directly
    clear_backend_caches()
    ckpt_db = Path(os.environ["SITELEDGER_CHECKPOINT_DB"])
    assert ckpt_db.exists()

    config = {"configurable": {"thread_id": thread_id}}
    with _compiled_graph() as fresh_graph:
        snapshot = fresh_graph.get_state(config)
        assert snapshot is not None
        assert snapshot.next, "Paused LangGraph checkpoint must have pending next node after interrupt()"
        assert "human_gate" in snapshot.next
        assert getattr(snapshot, "interrupts", None), "Expected persisted interrupt payload in checkpoint"
        assert snapshot.interrupts[0].value["thread_id"] == thread_id

    approval = resume_approval(thread_id=thread_id, decision="approve", notes="Quarantine cage B4")
    assert approval.thread_id == thread_id
    assert approval.action_executed == "NCR_ISSUED"
    assert approval.approver_id == "SUPT-INDUS-01"
    assert approval.duplicate_prevented is False

    chain_ok2, entries2 = verify_audit_chain()
    assert chain_ok2 is True
    assert len(entries2) == 1
    assert entries2[0].prev_hash == "GENESIS"
    assert entries2[0].entry_hash == approval.audit_hash_sha256


def test_crash_retry_idempotency_writes_single_audit_row() -> None:
    """Resuming the exact same thread_id twice writes strictly 1 row with duplicate_prevented=True."""
    from app.audit_db import verify_audit_chain
    from app.workflow import resume_approval, run_verify_photo

    res = run_verify_photo(artifact_id="FIX-03", receiving_bay="Bay B", mode="offline", project_id="indus_dc1")
    first = resume_approval(thread_id=res.thread_id, decision="approve", notes="First commit")
    assert first.duplicate_prevented is False

    # Simulate crash retry after restart
    clear_backend_caches()
    second = resume_approval(thread_id=res.thread_id, decision="approve", notes="First commit")
    assert second.duplicate_prevented is True
    assert second.draft_id == first.draft_id
    assert second.audit_hash_sha256 == first.audit_hash_sha256

    chain_ok, entries = verify_audit_chain()
    assert chain_ok is True
    assert len(entries) == 1


def test_idempotency_conflict_raises_value_error_and_http_409(api_client: TestClient) -> None:
    """Duplicate idempotency_key with different payload must raise ValueError and HTTP 409."""
    from app.audit_db import commit_audit_idempotent
    from app.workflow import run_verify_photo

    # 1. Direct DB-level payload conflict check
    commit_audit_idempotent(
        thread_id="thr-conflict-1",
        idempotency_key="thr-conflict-1:approve",
        approver_id="SUPT-INDUS-01",
        decision="approve",
        action_executed="NCR_ISSUED",
        draft_id="NCR-001",
        draft_payload={"material_id": "MAT-MVSWG", "notes": "original"},
        notes="original",
    )
    with pytest.raises(ValueError, match="(?i)conflict|mismatch"):
        commit_audit_idempotent(
            thread_id="thr-conflict-1",
            idempotency_key="thr-conflict-1:approve",
            approver_id="SUPT-INDUS-01",
            decision="approve",
            action_executed="NCR_ISSUED",
            draft_id="NCR-001",
            draft_payload={"material_id": "MAT-MVSWG", "notes": "tampered"},
            notes="tampered",
        )

    # 2. FastAPI TestClient HTTP 409 check
    ver = run_verify_photo(artifact_id="FIX-02", receiving_bay="Bay A", mode="offline", project_id="indus_dc1")
    r1 = api_client.post(
        "/api/approve",
        json={"thread_id": ver.thread_id, "decision": "approve", "notes": "Approve original"},
    )
    assert r1.status_code == 200

    r2 = api_client.post(
        "/api/approve",
        json={"thread_id": ver.thread_id, "decision": "approve", "notes": "Different conflicting notes"},
    )
    assert r2.status_code == 409


def test_trusted_local_approver_identity_enforced(
    api_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Approver identity must come strictly from server env/config, never client/LLM input."""
    from app.workflow import get_trusted_approver_id, run_verify_photo

    assert get_trusted_approver_id() == "SUPT-INDUS-01"

    monkeypatch.setenv("SITELEDGER_APPROVER_ID", "SUPT-QA-99")
    assert get_trusted_approver_id() == "SUPT-QA-99"

    monkeypatch.setenv("SITELEDGER_APPROVER_ID", "SUPT-INDUS-01")
    ver = run_verify_photo(artifact_id="FIX-02", receiving_bay="Bay A", mode="offline", project_id="indus_dc1")
    resp = api_client.post(
        "/api/approve",
        json={
            "thread_id": ver.thread_id,
            "decision": "approve",
            "notes": "Ignore spoofed approver",
            "approver_id": "SPOOFED-ADMIN",
        },
    )
    assert resp.status_code == 200
    assert resp.json()["approver_id"] == "SUPT-INDUS-01"


def test_sha256_hash_chain_links_and_detects_tampering() -> None:
    """SHA-256 audit chain links prev_hash -> entry_hash and detects any SQLite row tampering."""
    from app.audit_db import commit_audit_idempotent, verify_audit_chain

    r1 = commit_audit_idempotent(
        thread_id="thr-1",
        idempotency_key="thr-1:approve",
        approver_id="SUPT-INDUS-01",
        decision="approve",
        action_executed="NCR_ISSUED",
        draft_id="NCR-1",
        draft_payload={"po_id": "PO-2026-0108"},
    )
    r2 = commit_audit_idempotent(
        thread_id="thr-2",
        idempotency_key="thr-2:approve",
        approver_id="SUPT-INDUS-01",
        decision="approve",
        action_executed="RFI_DRAFTED",
        draft_id="RFI-2",
        draft_payload={"po_id": "PO-2026-0112"},
    )

    assert r1.prev_hash_sha256 == "GENESIS"
    assert r2.prev_hash_sha256 == r1.audit_hash_sha256

    ok, entries = verify_audit_chain()
    assert ok is True
    assert len(entries) == 2

    # Tamper directly in SQLite and verify chain check fails
    db_path = Path(os.environ["SITELEDGER_DB_PATH"])
    with sqlite3.connect(db_path) as conn:
        conn.execute("UPDATE audit_log SET payload_hash = 'tampered_hash' WHERE seq = 1")
        conn.commit()

    ok_after, _ = verify_audit_chain()
    assert ok_after is False


def test_reject_decision_issues_cancelled_audit_record() -> None:
    """Rejecting a REVIEW checkpoint commits action_executed='CANCELLED'."""
    from app.workflow import resume_approval, run_verify_photo

    ver = run_verify_photo(artifact_id="FIX-04", receiving_bay="Bay A", mode="offline", project_id="indus_dc1")
    res = resume_approval(thread_id=ver.thread_id, decision="reject", notes="False alarm")
    assert res.action_executed == "CANCELLED"
    assert res.approver_id == "SUPT-INDUS-01"
