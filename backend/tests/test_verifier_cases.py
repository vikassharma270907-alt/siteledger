"""Deterministic compliance verifier tests across FIX-01..FIX-10 in $0.00 offline mode."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

from conftest import BACKEND_DIR, FIXTURES_DIR


def test_calibrated_confidence_formula() -> None:
    """Verify compute_calibrated_confidence implements exact specification formula."""
    from app.verifier import compute_calibrated_confidence

    # clip(w_tier * (0.4 + 0.6 * a_cross) * (0.5 + 0.5 * c_fields), 0.0, 0.99)
    conf_qr, reasons = compute_calibrated_confidence(0.98, 1.0, 1.0)
    assert conf_qr == pytest.approx(0.98, abs=1e-4)
    assert len(reasons) >= 1

    conf_conflict, _ = compute_calibrated_confidence(0.85, 0.5, 0.8)
    expected = round(min(0.99, max(0.0, 0.85 * (0.4 + 0.6 * 0.5) * (0.5 + 0.5 * 0.8))), 4)
    assert conf_conflict == pytest.approx(expected, abs=1e-3)

    conf_cap, _ = compute_calibrated_confidence(1.5, 1.0, 1.0)
    assert conf_cap <= 0.99


def test_fix01_clean_match_offline() -> None:
    """FIX-01 -> MATCH, needs_human=False, $0.00 offline cost, MAT-MVSWG."""
    from app.workflow import run_verify_photo

    res = run_verify_photo(artifact_id="FIX-01", receiving_bay="Bay A", mode="offline", project_id="indus_dc1")
    assert res.verdict == "MATCH"
    assert res.needs_human is False
    assert res.po_id == "PO-2026-0108"
    assert res.material_id == "MAT-MVSWG"
    assert res.estimated_cost_usd == 0.0
    assert res.mode_used == "offline"
    assert res.confidence >= 0.78
    # Documented in CONTRACTS.md: offline OCR tier, full agreement and completeness.
    assert res.confidence == pytest.approx(0.85, abs=1e-4)
    assert res.faces_redacted == 0
    assert res.privacy_blocked is False
    assert res.cascade is None


def test_fix02_rev_b_mismatch_face_redaction_and_s1_cascade() -> None:
    """FIX-02 -> HOLD, faces_redacted >= 1, Rev B vs Rev C, S1 cascade (+2d, $360k, $324k net)."""
    from app.workflow import run_verify_photo

    res = run_verify_photo(artifact_id="FIX-02", receiving_bay="Bay A", mode="offline", project_id="indus_dc1")
    assert res.verdict == "HOLD"
    assert res.needs_human is True
    assert res.faces_redacted >= 1
    assert res.po_id == "PO-2026-0108"
    assert res.material_id == "MAT-MVSWG"
    assert res.estimated_cost_usd == 0.0
    assert res.confidence == pytest.approx(0.799, abs=1e-4)

    rev_diffs = [d for d in res.field_diffs if "rev" in d.field.lower()]
    assert rev_diffs, "Expected revision field diff"
    assert any(d.expected == "Rev C" and d.observed == "Rev B" for d in rev_diffs)

    assert res.cascade is not None
    assert res.cascade.new_handover_day == 126
    assert res.cascade.net_slip_days == 2
    assert res.cascade.financial_exposure_usd == pytest.approx(360_000.0)
    assert res.cascade.recovery_cost_usd == pytest.approx(36_000.0)
    assert res.cascade.net_savings_usd == pytest.approx(324_000.0)


def test_fix03_busway_short_ship_and_wrong_bay_s2_cascade() -> None:
    """FIX-03 -> HOLD (qty 9 vs 12 & Bay B vs Bay A), S2 cascade (+2d, $360k, $347k net)."""
    from app.workflow import run_verify_photo

    res = run_verify_photo(artifact_id="FIX-03", receiving_bay="Bay B", mode="offline", project_id="indus_dc1")
    assert res.verdict == "HOLD"
    assert res.needs_human is True
    assert res.material_id == "MAT-BUSWAY"
    assert res.estimated_cost_usd == 0.0
    assert res.confidence == pytest.approx(0.799, abs=1e-4)

    diff_map = {d.field.lower(): d for d in res.field_diffs}
    assert any(
        d.expected == "12" and d.observed == "9" and d.severity in {"HOLD", "CONFLICT"}
        for d in res.field_diffs
    )
    assert any(
        "bay" in k and d.expected == "Bay A" and d.observed == "Bay B"
        for k, d in diff_map.items()
    )

    assert res.cascade is not None
    assert res.cascade.new_handover_day == 126
    assert res.cascade.net_slip_days == 2
    assert res.cascade.financial_exposure_usd == pytest.approx(360_000.0)
    assert res.cascade.recovery_cost_usd == pytest.approx(13_000.0)
    assert res.cascade.net_savings_usd == pytest.approx(347_000.0)


def test_fix04_conflicting_qty_preserves_both_candidates() -> None:
    """FIX-04 -> REVIEW, confidence < 0.78, preserves BOTH qty 9 and 12 without guessing, cascade is None."""
    from app.workflow import run_verify_photo

    res = run_verify_photo(artifact_id="FIX-04", receiving_bay="Bay A", mode="offline", project_id="indus_dc1")
    assert res.verdict == "REVIEW"
    assert res.needs_human is True
    assert res.confidence < 0.78
    assert res.confidence == pytest.approx(0.5695, abs=1e-4)
    assert res.cascade is None
    assert res.estimated_cost_usd == 0.0

    qty_text = " ".join(
        f"{d.field} {d.expected} {d.observed}" for d in res.field_diffs
    ) + " " + " ".join(c.quote for c in res.citations)
    assert "9" in qty_text and "12" in qty_text


def test_fix05_glare_dusty_low_confidence_review() -> None:
    """FIX-05 -> REVIEW (glare/dusty low contrast), confidence < 0.78, needs_human=True."""
    from app.workflow import run_verify_photo

    res = run_verify_photo(artifact_id="FIX-05", receiving_bay="Bay A", mode="offline", project_id="indus_dc1")
    assert res.verdict == "REVIEW"
    assert res.needs_human is True
    assert res.confidence < 0.78
    assert res.estimated_cost_usd == 0.0


def test_fix06_unknown_tag_unmatched() -> None:
    """FIX-06 -> UNMATCHED, needs_human=True, confidence < 0.78, never invents PO/material."""
    from app.workflow import run_verify_photo

    res = run_verify_photo(artifact_id="FIX-06", receiving_bay="Bay A", mode="offline", project_id="indus_dc1")
    assert res.verdict == "UNMATCHED"
    assert res.needs_human is True
    assert res.confidence < 0.78
    assert res.confidence == pytest.approx(0.2, abs=1e-4)
    assert res.material_id is None
    assert res.cascade is None
    assert res.estimated_cost_usd == 0.0


def test_fix07_qr_coded_ups_match() -> None:
    """FIX-07 -> MATCH (QR-coded U-1A, confidence >= 0.90, MAT-UPS)."""
    from app.workflow import run_verify_photo

    res = run_verify_photo(artifact_id="FIX-07", receiving_bay="Bay B", mode="offline", project_id="indus_dc1")
    assert res.verdict == "MATCH"
    assert res.needs_human is False
    assert res.po_id == "PO-2026-0115"
    assert res.material_id == "MAT-UPS"
    assert res.confidence >= 0.90
    assert res.confidence == pytest.approx(0.98, abs=1e-4)
    assert res.estimated_cost_usd == 0.0


def test_fix08_zero_shot_holdout_chiller_no_hardcoding() -> None:
    """FIX-08 -> Zero-shot unseen holdout_chiller_ch01 (PO-2026-0999, CH-01, Rev C vs D) -> HOLD."""
    from app.workflow import run_verify_photo

    # Verify zero hardcoding in verifier and CPM engine
    for rel in ("app/verifier.py", "app/cpm_engine.py"):
        src = (BACKEND_DIR / rel).read_text(encoding="utf-8")
        for forbidden in ("PO-2026-0999", "CH-01", "MAT-CHILLER", "holdout_chiller"):
            assert forbidden not in src, f"Hardcoded holdout reference {forbidden!r} found in {rel}"

    res = run_verify_photo(
        artifact_id="FIX-08",
        receiving_bay="Bay D",
        mode="offline",
        project_id="holdout_chiller_ch01",
    )
    assert res.project_id == "holdout_chiller_ch01"
    assert res.verdict == "HOLD"
    assert res.needs_human is True
    assert res.po_id == "PO-2026-0999"
    assert res.material_id == "MAT-CHILLER"
    assert any(d.expected == "Rev D" and d.observed == "Rev C" for d in res.field_diffs)
    assert res.confidence == pytest.approx(0.799, abs=1e-4)
    assert res.estimated_cost_usd == 0.0


def test_fix09_audio_sitewalk_gen04_cascade() -> None:
    """FIX-09 -> Audio site-walk [00:42-00:54], MAT-GEN, +15d -> $1,080k exposure, $790k net saved."""
    from app.workflow import run_verify_audio

    res = run_verify_audio(
        artifact_id="FIX-09",
        zone_id="Zone-GenYard",
        synthetic_speaker_role="ROLE-SUPT-01",
        mode="offline",
        project_id="indus_dc1",
    )
    assert res.needs_human is True
    assert res.estimated_cost_usd == 0.0
    assert res.mode_used == "offline"
    assert len(res.decisions) >= 1
    d0 = res.decisions[0]
    assert d0.material_id == "MAT-GEN"
    assert d0.target_po == "PO-2026-0112"
    assert d0.estimated_delay_days == 15
    assert d0.start_sec == pytest.approx(42.0)
    assert d0.end_sec == pytest.approx(54.0)

    assert any(c.audio_timestamp == "[00:42-00:54]" for c in res.citations)

    assert len(res.cascades) >= 1
    c0 = res.cascades[0]
    assert c0.material_id == "MAT-GEN"
    assert c0.new_handover_day == 130
    assert c0.net_slip_days == 6
    assert c0.financial_exposure_usd == pytest.approx(1_080_000.0)
    assert c0.recovery_cost_usd == pytest.approx(110_000.0)
    assert c0.net_savings_usd == pytest.approx(790_000.0)
    assert c0.unrecovered_days == 1


def test_fix10_shockwatch_red_triggers_hold() -> None:
    """FIX-10 -> ShockWatch red impact sticker -> shockwatch_triggered=True, HOLD, needs_human=True."""
    from app.workflow import run_verify_photo

    res = run_verify_photo(artifact_id="FIX-10", receiving_bay="Bay A", mode="offline", project_id="indus_dc1")
    assert res.shockwatch_triggered is True
    assert res.verdict == "HOLD"
    assert res.needs_human is True
    assert res.confidence == pytest.approx(0.799, abs=1e-4)
    assert res.material_id == "MAT-MVSWG"
    assert res.estimated_cost_usd == 0.0


def test_hybrid_mode_visible_fallback_when_gemini_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    """When GEMINI_API_KEY is set and Gemini fails, extract_label_pipeline visibly falls back to offline."""
    from app import extractors

    monkeypatch.setenv("GEMINI_API_KEY", "synthetic-fake-key")
    fix01 = str(FIXTURES_DIR / "FIX-01.png")

    with patch("google.genai.Client", side_effect=RuntimeError("Simulated 429 quota error")):
        out = extractors.extract_label_pipeline(fix01, document_id="FIX-01", mode="hybrid")
        assert out["estimated_cost_usd"] == 0.0
        assert out["ocr_evidence"].po_number == "PO-2026-0108"
        # Visible fallback indication in mode_used or fallback note
        fallback_text = f"{out.get('mode_used', '')} {out.get('fallback_reason', '')}".lower()
        assert "fallback" in fallback_text or "offline" in fallback_text
