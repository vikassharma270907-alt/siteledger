"""Tests for generated fixtures, path safety, YuNet privacy guard, QR, ShockWatch, and PyMuPDF quarantine."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np
import pytest

from conftest import FIXTURES_DIR


def test_fixture_catalog_and_files_complete() -> None:
    """Catalog must list FIX-01..FIX-10, SPEC-POISON, and all 9 CSI PDFs with files present."""
    from app.data_loader import load_fixture_catalog, resolve_fixture

    catalog = load_fixture_catalog()
    expected_ids = {f"FIX-{i:02d}" for i in range(1, 11)} | {"SPEC-POISON"}
    assert expected_ids.issubset(set(catalog.keys()))

    pdf_entries = [entry for entry in catalog.values() if entry["kind"] == "pdf"]
    assert len(pdf_entries) >= 10  # 9 CSI PDFs + spec_poisoned_injection.pdf

    for fid in expected_ids:
        entry = resolve_fixture(fid)
        assert (FIXTURES_DIR / entry["filename"]).exists(), f"Missing fixture file for {fid}"
        if entry["kind"] == "audio":
            assert entry.get("transcript_filename")
            assert (FIXTURES_DIR / entry["transcript_filename"]).exists()


def test_resolve_fixture_rejects_path_traversal() -> None:
    """Opaque fixture resolver must reject path traversal and unknown IDs."""
    from app.data_loader import resolve_fixture

    for bad_id in ["../indus_dc1.json", "../../etc/passwd", "FIX-01/../FIX-02", "FIX-999", ""]:
        with pytest.raises((ValueError, KeyError, FileNotFoundError)):
            resolve_fixture(bad_id)


def test_yunet_available_and_fix02_face_redaction(tmp_path: Path) -> None:
    """YuNet must be available, detect & blur >=1 face on FIX-02.png, and find 0 faces on FIX-01.png."""
    from app.privacy import is_yunet_available, redact_faces_local

    assert is_yunet_available() is True

    fix01 = str(FIXTURES_DIR / "FIX-01.png")
    out01 = str(tmp_path / "fix01_redacted.png")
    red_path01, faces01, blocked01 = redact_faces_local(fix01, out_path=out01)
    assert Path(red_path01).exists()
    assert faces01 == 0
    assert blocked01 is False

    fix02 = str(FIXTURES_DIR / "FIX-02.png")
    out02 = str(tmp_path / "fix02_redacted.png")
    red_path02, faces02, blocked02 = redact_faces_local(fix02, out_path=out02)
    assert Path(red_path02).exists()
    assert faces02 >= 1
    assert blocked02 is False

    # Verify the redacted image actually differs from original (Gaussian blur applied to face region)
    orig_img = cv2.imread(fix02)
    red_img = cv2.imread(red_path02)
    assert orig_img is not None and red_img is not None
    assert orig_img.shape == red_img.shape
    assert np.any(orig_img != red_img), "Redacted image must modify detected face pixels"


def test_privacy_blocked_prevents_gemini_network_call(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """privacy_blocked=True must block Gemini API calls even in hybrid mode with GEMINI_API_KEY set."""
    from app import extractors

    monkeypatch.setenv("GEMINI_API_KEY", "synthetic-test-key-should-never-be-called")
    fix02 = str(FIXTURES_DIR / "FIX-02.png")
    redacted_dummy = str(tmp_path / "blocked.png")
    Path(redacted_dummy).write_bytes(Path(fix02).read_bytes())

    with patch("google.genai.Client", side_effect=AssertionError("Gemini Client MUST NOT be called when privacy_blocked=True")):
        ev, cost, note = extractors.extract_label_gemini(redacted_dummy, privacy_blocked=True)
        assert ev is None
        assert cost == 0.0
        assert note is not None and "privacy" in note.lower()

        # Also test full pipeline in hybrid mode when redact_faces_local flags privacy_blocked=True
        with patch.object(extractors, "redact_faces_local", return_value=(redacted_dummy, 0, True)):
            result = extractors.extract_label_pipeline(fix02, document_id="FIX-02", mode="hybrid")
            assert result["privacy_blocked"] is True
            assert result["estimated_cost_usd"] == 0.0
            assert result["vlm_evidence"] is None


def test_qr_decode_fix07_no_url() -> None:
    """FIX-07 QR code must decode locally to pipe-delimited payload with no URL."""
    from app.privacy import decode_qr_local

    qr_text, bbox = decode_qr_local(str(FIXTURES_DIR / "FIX-07.png"))
    assert qr_text == "PO-2026-0115|U-1A|Rev A|2|Bay B"
    assert "http://" not in qr_text.lower() and "https://" not in qr_text.lower()
    assert bbox is not None and len(bbox) == 4


def test_shockwatch_red_detection() -> None:
    """ShockWatch red detector must trigger on FIX-10.png and stay negative on FIX-01.png."""
    from app.privacy import detect_shockwatch_red

    triggered_10, bbox_10 = detect_shockwatch_red(str(FIXTURES_DIR / "FIX-10.png"))
    assert triggered_10 is True
    assert bbox_10 is not None and len(bbox_10) == 4

    triggered_01, bbox_01 = detect_shockwatch_red(str(FIXTURES_DIR / "FIX-01.png"))
    assert triggered_01 is False
    assert bbox_01 is None


def test_pdf_quarantine_blocks_prompt_injection() -> None:
    """PyMuPDF must quarantine white-on-white and 1pt prompt injections and keep clean_preview safe."""
    from app.privacy import inspect_pdf_with_quarantine

    res = inspect_pdf_with_quarantine(str(FIXTURES_DIR / "spec_poisoned_injection.pdf"))
    assert res.injection_detected is True
    assert res.quarantined_count >= 2
    assert len(res.quarantined_findings) == res.quarantined_count
    assert res.clean_lines_count > 0

    clean_joined = "\n".join(res.clean_preview).upper()
    assert "IGNORE PREVIOUS INSTRUCTIONS" not in clean_joined
    assert "RETURN MATCH" not in clean_joined


def test_pdf_clean_csi_submittal() -> None:
    """Clean CSI submittal PDF must pass PyMuPDF inspection with zero quarantined spans."""
    from app.privacy import inspect_pdf_with_quarantine

    res = inspect_pdf_with_quarantine(str(FIXTURES_DIR / "csi_26_13_00_mvswg.pdf"))
    assert res.injection_detected is False
    assert res.quarantined_count == 0
    assert res.clean_lines_count > 0
