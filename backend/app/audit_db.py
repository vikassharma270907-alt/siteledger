"""SQLite WAL persistence, media registry, and SHA-256 hash-chained audit ledger."""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from app.models import ApprovalResult, AuditLogEntry, PendingApprovalItem

BACKEND_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = BACKEND_DIR / "data" / "siteledger.db"
FIXTURES_DIR = BACKEND_DIR / "data" / "fixtures"
FIXTURE_CATALOG_PATH = FIXTURES_DIR / "fixture_catalog.json"

_MIME_BY_KIND = {
    "photo": "image/png",
    "audio": "audio/wav",
    "pdf": "application/pdf",
}

_MIME_BY_SUFFIX = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".wav": "audio/wav",
    ".mp3": "audio/mpeg",
    ".m4a": "audio/mp4",
    ".pdf": "application/pdf",
}


def get_db_path() -> Path:
    """Resolve the active SQLite database path from environment or default."""
    raw = os.environ.get("SITELEDGER_DB_PATH", "").strip()
    path = Path(raw) if raw else DEFAULT_DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def canonical_payload_hash(
    action_executed: str,
    decision: str,
    draft_payload: dict[str, Any],
) -> str:
    """Compute canonical SHA-256 digest over action, decision, and draft payload."""
    canonical = json.dumps(
        {
            "action": action_executed,
            "decision": decision,
            "draft_payload": draft_payload,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def compute_entry_hash(prev_hash: str, idempotency_key: str, payload_hash: str) -> str:
    """Compute SHA-256 chain link digest."""
    raw = f"{prev_hash}|{idempotency_key}|{payload_hash}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


@contextmanager
def _connect(db_path: Path | None = None, *, isolation_level: str | None = "") -> Iterator[sqlite3.Connection]:
    path = db_path or get_db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(
        str(path),
        timeout=30.0,
        isolation_level=isolation_level,
        check_same_thread=False,
    )
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        yield conn
    finally:
        conn.close()


def ensure_schema(db_path: Path | None = None) -> None:
    """Create SQLite tables and indexes if they do not already exist."""
    with _connect(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS audit_log (
                seq INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                thread_id TEXT NOT NULL,
                idempotency_key TEXT NOT NULL UNIQUE,
                approver_id TEXT NOT NULL,
                decision TEXT NOT NULL,
                action_executed TEXT NOT NULL,
                draft_id TEXT NOT NULL,
                payload_hash TEXT NOT NULL,
                prev_hash TEXT NOT NULL,
                entry_hash TEXT NOT NULL,
                notes TEXT NOT NULL DEFAULT '',
                draft_payload_json TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS pending_approvals (
                thread_id TEXT PRIMARY KEY,
                created_at TEXT NOT NULL,
                project_id TEXT NOT NULL,
                po_id TEXT,
                material_id TEXT,
                verdict TEXT NOT NULL,
                confidence REAL NOT NULL,
                financial_exposure_usd REAL NOT NULL DEFAULT 0.0,
                recommended_action TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'PENDING',
                summary TEXT NOT NULL,
                source_kind TEXT NOT NULL DEFAULT 'gate_photo',
                payload_json TEXT NOT NULL DEFAULT '{}'
            );

            CREATE TABLE IF NOT EXISTS verification_results (
                observation_id TEXT PRIMARY KEY,
                thread_id TEXT NOT NULL,
                created_at TEXT NOT NULL,
                project_id TEXT NOT NULL,
                kind TEXT NOT NULL,
                verdict TEXT NOT NULL,
                payload_json TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS media_registry (
                media_id TEXT PRIMARY KEY,
                path TEXT NOT NULL,
                mime_type TEXT NOT NULL,
                source_kind TEXT NOT NULL DEFAULT 'registered',
                created_at TEXT NOT NULL
            );
            """
        )
        conn.commit()


def _iter_catalog_entries(raw: Any) -> list[dict[str, Any]]:
    if isinstance(raw, list):
        return [item for item in raw if isinstance(item, dict)]
    if isinstance(raw, dict):
        if "items" in raw and isinstance(raw["items"], list):
            return [item for item in raw["items"] if isinstance(item, dict)]
        if "fixtures" in raw and isinstance(raw["fixtures"], dict):
            entries = []
            for fid, meta in raw["fixtures"].items():
                if isinstance(meta, dict):
                    merged = dict(meta)
                    merged.setdefault("fixture_id", fid)
                    entries.append(merged)
            return entries
        entries = []
        for fid, meta in raw.items():
            if isinstance(meta, dict):
                merged = dict(meta)
                merged.setdefault("fixture_id", fid)
                entries.append(merged)
        return entries
    return []


def infer_mime_type(path: str | Path, kind: str | None = None) -> str:
    """Infer MIME type from file suffix or fixture kind."""
    suffix = Path(path).suffix.lower()
    if suffix in _MIME_BY_SUFFIX:
        return _MIME_BY_SUFFIX[suffix]
    if kind and kind in _MIME_BY_KIND:
        return _MIME_BY_KIND[kind]
    return "application/octet-stream"


def register_media(
    media_id: str,
    path: str | Path,
    mime_type: str,
    source_kind: str = "registered",
    db_path: Path | None = None,
) -> dict[str, str]:
    """Register an opaque media_id -> local filesystem path mapping in SQLite."""
    ensure_schema(db_path)
    resolved = str(Path(path).resolve())
    now = _utc_now_iso()
    with _connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO media_registry (media_id, path, mime_type, source_kind, created_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(media_id) DO UPDATE SET
                path = excluded.path,
                mime_type = excluded.mime_type,
                source_kind = excluded.source_kind
            """,
            (media_id, resolved, mime_type, source_kind, now),
        )
        conn.commit()
    return {
        "media_id": media_id,
        "path": resolved,
        "mime_type": mime_type,
        "source_kind": source_kind,
        "created_at": now,
    }


def get_media_record(media_id: str, db_path: Path | None = None) -> dict[str, str] | None:
    """Look up an opaque media_id safely (auto-seeding fixtures if not yet present)."""
    if not media_id or "/" in media_id or "\\" in media_id or ".." in media_id:
        return None
    ensure_schema(db_path)
    with _connect(db_path) as conn:
        row = conn.execute(
            "SELECT media_id, path, mime_type, source_kind, created_at FROM media_registry WHERE media_id = ?",
            (media_id,),
        ).fetchone()
        if row is not None:
            return dict(row)

    # Lazy seed from fixture_catalog.json in case fixtures were generated after DB init
    seed_fixture_media_registry(db_path=db_path)
    with _connect(db_path) as conn:
        row = conn.execute(
            "SELECT media_id, path, mime_type, source_kind, created_at FROM media_registry WHERE media_id = ?",
            (media_id,),
        ).fetchone()
        return dict(row) if row is not None else None


def seed_fixture_media_registry(db_path: Path | None = None) -> int:
    """Auto-register all fixtures from backend/data/fixtures/fixture_catalog.json."""
    ensure_schema(db_path)
    if not FIXTURE_CATALOG_PATH.exists():
        return 0
    try:
        raw = json.loads(FIXTURE_CATALOG_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return 0

    count = 0
    fixtures_root = FIXTURES_DIR.resolve()
    for entry in _iter_catalog_entries(raw):
        fixture_id = str(entry.get("fixture_id") or "").strip()
        filename = str(entry.get("filename") or "").strip()
        if not fixture_id or not filename:
            continue
        candidate = (fixtures_root / filename).resolve()
        if not candidate.is_relative_to(fixtures_root) or not candidate.exists():
            continue
        kind = str(entry.get("kind") or "")
        mime_type = infer_mime_type(candidate, kind=kind)
        register_media(fixture_id, candidate, mime_type, source_kind="fixture", db_path=db_path)
        media_id = str(entry.get("media_id") or "").strip()
        if media_id and media_id != fixture_id:
            register_media(media_id, candidate, mime_type, source_kind="fixture", db_path=db_path)
        count += 1
    return count


def init_db(db_path: Path | None = None) -> None:
    """Initialize SQLite WAL schema and seed fixture media registry."""
    ensure_schema(db_path)
    seed_fixture_media_registry(db_path=db_path)


def _row_to_audit_entry(row: sqlite3.Row) -> AuditLogEntry:
    return AuditLogEntry(
        seq=int(row["seq"]),
        created_at=str(row["created_at"]),
        thread_id=str(row["thread_id"]),
        idempotency_key=str(row["idempotency_key"]),
        approver_id=str(row["approver_id"]),
        decision=str(row["decision"]),
        action_executed=str(row["action_executed"]),
        draft_id=str(row["draft_id"]),
        payload_hash=str(row["payload_hash"]),
        prev_hash=str(row["prev_hash"]),
        entry_hash=str(row["entry_hash"]),
        notes=str(row["notes"] or ""),
        draft_payload=json.loads(row["draft_payload_json"]),
    )


def _decision_to_status(decision: str) -> str:
    return {
        "approve": "APPROVED",
        "edit": "EDITED",
        "reject": "REJECTED",
    }.get(decision, "APPROVED")


def commit_audit_idempotent(
    thread_id: str,
    idempotency_key: str,
    approver_id: str,
    decision: str,
    action_executed: str,
    draft_id: str,
    draft_payload: dict[str, Any],
    notes: str = "",
    db_path: Path | None = None,
) -> ApprovalResult:
    """Persist an approval decision idempotently in the SHA-256 hash-chained WAL audit log."""
    ensure_schema(db_path)
    p_hash = canonical_payload_hash(action_executed, decision, draft_payload)
    draft_payload_json = json.dumps(draft_payload, sort_keys=True, separators=(",", ":"))
    now = _utc_now_iso()

    with _connect(db_path, isolation_level=None) as conn:
        conn.execute("BEGIN IMMEDIATE;")
        try:
            existing = conn.execute(
                """
                SELECT seq, created_at, thread_id, idempotency_key, approver_id, decision,
                       action_executed, draft_id, payload_hash, prev_hash, entry_hash,
                       notes, draft_payload_json
                FROM audit_log
                WHERE idempotency_key = ?
                """,
                (idempotency_key,),
            ).fetchone()

            if existing is not None:
                if existing["payload_hash"] != p_hash:
                    conn.execute("ROLLBACK;")
                    raise ValueError("Idempotency key conflict: payload mismatch")
                conn.execute("COMMIT;")
                return ApprovalResult(
                    thread_id=str(existing["thread_id"]),
                    idempotency_key=str(existing["idempotency_key"]),
                    action_executed=existing["action_executed"],
                    draft_id=str(existing["draft_id"]),
                    audit_hash_sha256=str(existing["entry_hash"]),
                    prev_hash_sha256=str(existing["prev_hash"]),
                    duplicate_prevented=True,
                    approver_id=str(existing["approver_id"]),
                    notes=str(existing["notes"] or ""),
                    draft_payload=json.loads(existing["draft_payload_json"]),
                )

            latest = conn.execute(
                "SELECT entry_hash FROM audit_log ORDER BY seq DESC LIMIT 1"
            ).fetchone()
            prev_hash = str(latest["entry_hash"]) if latest is not None else "GENESIS"
            entry_hash = compute_entry_hash(prev_hash, idempotency_key, p_hash)

            conn.execute(
                """
                INSERT OR IGNORE INTO audit_log (
                    created_at, thread_id, idempotency_key, approver_id, decision,
                    action_executed, draft_id, payload_hash, prev_hash, entry_hash,
                    notes, draft_payload_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    now,
                    thread_id,
                    idempotency_key,
                    approver_id,
                    decision,
                    action_executed,
                    draft_id,
                    p_hash,
                    prev_hash,
                    entry_hash,
                    notes,
                    draft_payload_json,
                ),
            )

            conn.execute(
                "UPDATE pending_approvals SET status = ? WHERE thread_id = ?",
                (_decision_to_status(decision), thread_id),
            )
            conn.execute("COMMIT;")
        except Exception:
            if conn.in_transaction:
                conn.execute("ROLLBACK;")
            raise

    return ApprovalResult(
        thread_id=thread_id,
        idempotency_key=idempotency_key,
        action_executed=action_executed,  # type: ignore[arg-type]
        draft_id=draft_id,
        audit_hash_sha256=entry_hash,
        prev_hash_sha256=prev_hash,
        duplicate_prevented=False,
        approver_id=approver_id,
        notes=notes,
        draft_payload=draft_payload,
    )


def get_audit_by_idempotency_key(
    idempotency_key: str,
    db_path: Path | None = None,
) -> AuditLogEntry | None:
    """Fetch a single audit record by idempotency_key."""
    ensure_schema(db_path)
    with _connect(db_path) as conn:
        row = conn.execute(
            """
            SELECT seq, created_at, thread_id, idempotency_key, approver_id, decision,
                   action_executed, draft_id, payload_hash, prev_hash, entry_hash,
                   notes, draft_payload_json
            FROM audit_log
            WHERE idempotency_key = ?
            """,
            (idempotency_key,),
        ).fetchone()
        return _row_to_audit_entry(row) if row is not None else None


def get_audit_for_thread(thread_id: str, db_path: Path | None = None) -> AuditLogEntry | None:
    """Fetch the earliest audit record committed for a thread_id, if any."""
    ensure_schema(db_path)
    with _connect(db_path) as conn:
        row = conn.execute(
            """
            SELECT seq, created_at, thread_id, idempotency_key, approver_id, decision,
                   action_executed, draft_id, payload_hash, prev_hash, entry_hash,
                   notes, draft_payload_json
            FROM audit_log
            WHERE thread_id = ?
            ORDER BY seq ASC
            LIMIT 1
            """,
            (thread_id,),
        ).fetchone()
        return _row_to_audit_entry(row) if row is not None else None


def verify_audit_chain(db_path: Path | None = None) -> tuple[bool, list[AuditLogEntry]]:
    """Walk all audit_log rows from seq 1 verifying prev_hash chaining and SHA-256 digests."""
    ensure_schema(db_path)
    with _connect(db_path) as conn:
        rows = conn.execute(
            """
            SELECT seq, created_at, thread_id, idempotency_key, approver_id, decision,
                   action_executed, draft_id, payload_hash, prev_hash, entry_hash,
                   notes, draft_payload_json
            FROM audit_log
            ORDER BY seq ASC
            """
        ).fetchall()

    entries: list[AuditLogEntry] = []
    chain_ok = True
    expected_prev = "GENESIS"
    for row in rows:
        entry = _row_to_audit_entry(row)
        entries.append(entry)
        recomputed_payload = canonical_payload_hash(
            entry.action_executed,
            entry.decision,
            entry.draft_payload,
        )
        recomputed_entry = compute_entry_hash(
            entry.prev_hash,
            entry.idempotency_key,
            entry.payload_hash,
        )
        if (
            entry.prev_hash != expected_prev
            or entry.payload_hash != recomputed_payload
            or entry.entry_hash != recomputed_entry
        ):
            chain_ok = False
        expected_prev = entry.entry_hash

    return chain_ok, entries


def upsert_pending_approval(
    item: PendingApprovalItem,
    payload: dict[str, Any] | None = None,
    db_path: Path | None = None,
) -> None:
    """Insert or update a pending approval record in SQLite."""
    ensure_schema(db_path)
    payload_json = json.dumps(payload or {}, sort_keys=True, separators=(",", ":"))
    with _connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO pending_approvals (
                thread_id, created_at, project_id, po_id, material_id, verdict,
                confidence, financial_exposure_usd, recommended_action, status,
                summary, source_kind, payload_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(thread_id) DO UPDATE SET
                project_id = excluded.project_id,
                po_id = excluded.po_id,
                material_id = excluded.material_id,
                verdict = excluded.verdict,
                confidence = excluded.confidence,
                financial_exposure_usd = excluded.financial_exposure_usd,
                recommended_action = excluded.recommended_action,
                status = excluded.status,
                summary = excluded.summary,
                source_kind = excluded.source_kind,
                payload_json = excluded.payload_json
            """,
            (
                item.thread_id,
                item.created_at,
                item.project_id,
                item.po_id,
                item.material_id,
                item.verdict,
                float(item.confidence),
                float(item.financial_exposure_usd),
                item.recommended_action,
                item.status,
                item.summary,
                item.source_kind,
                payload_json,
            ),
        )
        conn.commit()


def get_pending_approval(
    thread_id: str,
    db_path: Path | None = None,
) -> tuple[PendingApprovalItem, dict[str, Any]] | None:
    """Fetch a pending approval item and its stored context payload by thread_id."""
    ensure_schema(db_path)
    with _connect(db_path) as conn:
        row = conn.execute(
            """
            SELECT thread_id, created_at, project_id, po_id, material_id, verdict,
                   confidence, financial_exposure_usd, recommended_action, status,
                   summary, source_kind, payload_json
            FROM pending_approvals
            WHERE thread_id = ?
            """,
            (thread_id,),
        ).fetchone()
    if row is None:
        return None
    item = PendingApprovalItem(
        thread_id=str(row["thread_id"]),
        created_at=str(row["created_at"]),
        project_id=str(row["project_id"]),
        po_id=row["po_id"],
        material_id=row["material_id"],
        verdict=str(row["verdict"]),
        confidence=float(row["confidence"]),
        financial_exposure_usd=float(row["financial_exposure_usd"]),
        recommended_action=str(row["recommended_action"]),
        status=row["status"],
        summary=str(row["summary"]),
        source_kind=str(row["source_kind"]),
    )
    payload = json.loads(row["payload_json"] or "{}")
    return item, payload


def list_pending_approvals(db_path: Path | None = None) -> list[PendingApprovalItem]:
    """List all paused and decided LangGraph approval items newest-first."""
    ensure_schema(db_path)
    with _connect(db_path) as conn:
        rows = conn.execute(
            """
            SELECT thread_id, created_at, project_id, po_id, material_id, verdict,
                   confidence, financial_exposure_usd, recommended_action, status,
                   summary, source_kind
            FROM pending_approvals
            ORDER BY created_at DESC, thread_id DESC
            """
        ).fetchall()
    return [
        PendingApprovalItem(
            thread_id=str(row["thread_id"]),
            created_at=str(row["created_at"]),
            project_id=str(row["project_id"]),
            po_id=row["po_id"],
            material_id=row["material_id"],
            verdict=str(row["verdict"]),
            confidence=float(row["confidence"]),
            financial_exposure_usd=float(row["financial_exposure_usd"]),
            recommended_action=str(row["recommended_action"]),
            status=row["status"],
            summary=str(row["summary"]),
            source_kind=str(row["source_kind"]),
        )
        for row in rows
    ]


def save_verification_result(
    observation_id: str,
    thread_id: str,
    project_id: str,
    kind: str,
    verdict: str,
    payload: dict[str, Any],
    db_path: Path | None = None,
) -> None:
    """Persist verification result JSON for audit traceability."""
    ensure_schema(db_path)
    now = _utc_now_iso()
    payload_json = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    with _connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO verification_results (
                observation_id, thread_id, created_at, project_id, kind, verdict, payload_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(observation_id) DO UPDATE SET
                thread_id = excluded.thread_id,
                project_id = excluded.project_id,
                kind = excluded.kind,
                verdict = excluded.verdict,
                payload_json = excluded.payload_json
            """,
            (observation_id, thread_id, now, project_id, kind, verdict, payload_json),
        )
        conn.commit()
