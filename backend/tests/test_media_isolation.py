"""Generated media (redacted images, uploads) must honor SITELEDGER_TEMP_DIR and never leak into backend/data."""

from __future__ import annotations

from pathlib import Path

import pytest

from conftest import DATA_DIR, FIXTURES_DIR


def _snapshot(directory: Path) -> set[str]:
    return {p.name for p in directory.iterdir()} if directory.is_dir() else set()


def test_redacted_default_path_uses_temp_dir(isolated_siteledger_env: Path) -> None:
    from app.privacy import get_redacted_dir, redact_faces_local

    temp_root = isolated_siteledger_env / "tmp_media"
    assert get_redacted_dir() == temp_root / "redacted"

    out_path, _, _ = redact_faces_local(str(FIXTURES_DIR / "FIX-01.png"))
    assert Path(out_path).resolve().is_relative_to(temp_root.resolve())
    assert Path(out_path).is_file()


def test_upload_artifact_uses_temp_dir(isolated_siteledger_env: Path) -> None:
    from app import workflow

    temp_root = isolated_siteledger_env / "tmp_media"
    assert workflow.get_uploads_dir() == temp_root / "uploads"

    artifact_id, target = workflow._save_upload_artifact(b"\x89PNG\r\n", "probe.png", "photo")
    assert artifact_id.startswith("UPL-")
    assert target.resolve().is_relative_to(temp_root.resolve())


def test_explicit_dir_overrides_take_precedence(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from app import workflow
    from app.privacy import get_redacted_dir

    monkeypatch.setenv("SITELEDGER_REDACTED_DIR", str(tmp_path / "red"))
    monkeypatch.setenv("SITELEDGER_UPLOADS_DIR", str(tmp_path / "up"))
    assert get_redacted_dir() == tmp_path / "red"
    assert workflow.get_uploads_dir() == tmp_path / "up"


def test_defaults_without_env(monkeypatch: pytest.MonkeyPatch) -> None:
    from app import workflow
    from app.privacy import get_redacted_dir

    for name in ("SITELEDGER_TEMP_DIR", "SITELEDGER_REDACTED_DIR", "SITELEDGER_UPLOADS_DIR"):
        monkeypatch.delenv(name, raising=False)
    assert get_redacted_dir() == DATA_DIR / "redacted"
    assert workflow.get_uploads_dir() == DATA_DIR / "uploads"


def test_photo_verification_does_not_touch_backend_data(api_client) -> None:
    before_red = _snapshot(DATA_DIR / "redacted")
    before_up = _snapshot(DATA_DIR / "uploads")

    png_bytes = (FIXTURES_DIR / "FIX-01.png").read_bytes()
    resp = api_client.post(
        "/api/verify-photo",
        files={"file": ("leak_probe.png", png_bytes, "image/png")},
        data={"receiving_bay": "Bay A", "mode": "offline", "project_id": "indus_dc1"},
    )
    assert resp.status_code == 200, resp.text

    assert _snapshot(DATA_DIR / "redacted") == before_red
    assert _snapshot(DATA_DIR / "uploads") == before_up
