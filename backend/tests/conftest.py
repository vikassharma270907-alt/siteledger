"""Shared pytest fixtures for SiteLedger verification suite."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Iterator

from fastapi.testclient import TestClient
import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BACKEND_DIR.parent
DATA_DIR = BACKEND_DIR / "data"
FIXTURES_DIR = DATA_DIR / "fixtures"

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


@pytest.fixture
def anyio_backend() -> str:
    """Restrict anyio async tests to asyncio backend."""
    return "asyncio"


@pytest.fixture(scope="session")
def api_client(tmp_path_factory: pytest.TempPathFactory) -> Iterator[TestClient]:
    """Session-scoped FastAPI TestClient so MCP StreamableHTTPSessionManager runs once."""
    session_dir = tmp_path_factory.mktemp("siteledger_session")
    prev_db = os.environ.get("SITELEDGER_DB_PATH")
    prev_ckpt = os.environ.get("SITELEDGER_CHECKPOINT_DB")
    os.environ["SITELEDGER_DB_PATH"] = str(session_dir / "session_siteledger.db")
    os.environ["SITELEDGER_CHECKPOINT_DB"] = str(session_dir / "session_checkpoints.db")
    try:
        from app.main import app

        with TestClient(app) as client:
            yield client
    finally:
        if prev_db is None:
            os.environ.pop("SITELEDGER_DB_PATH", None)
        else:
            os.environ["SITELEDGER_DB_PATH"] = prev_db
        if prev_ckpt is None:
            os.environ.pop("SITELEDGER_CHECKPOINT_DB", None)
        else:
            os.environ["SITELEDGER_CHECKPOINT_DB"] = prev_ckpt


@pytest.fixture(autouse=True)
def isolated_siteledger_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Isolate SQLite audit/checkpoint DBs and force offline $0 mode by default."""
    db_path = tmp_path / "siteledger_test.db"
    ckpt_path = tmp_path / "langgraph_checkpoints_test.db"
    monkeypatch.setenv("SITELEDGER_DB_PATH", str(db_path))
    monkeypatch.setenv("SITELEDGER_CHECKPOINT_DB", str(ckpt_path))
    monkeypatch.setenv("SITELEDGER_APPROVER_ID", "SUPT-INDUS-01")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    # Also ensure redacted/media output stays clean inside tmp_path if supported
    monkeypatch.setenv("SITELEDGER_TEMP_DIR", str(tmp_path / "tmp_media"))
    return tmp_path


def clear_backend_caches() -> None:
    """Best-effort reset of any module-level caches across simulated restarts."""
    for mod_name in ("app.workflow", "app.audit_db", "app.data_loader"):
        mod = sys.modules.get(mod_name)
        if mod is None:
            continue
        for attr in dir(mod):
            obj = getattr(mod, attr)
            if callable(obj) and hasattr(obj, "cache_clear"):
                obj.cache_clear()
