"""Hybrid-mode fallbacks must be visible in the API result, with a reason that never leaks the key."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from google.genai import errors as genai_errors

FAKE_KEY = "AQ.synthetic-test-key-0000000000000000000000000000"


def _client_raising(exc: Exception) -> MagicMock:
    client = MagicMock()
    client.models.generate_content.side_effect = exc
    return client


def _unauthenticated() -> genai_errors.ClientError:
    return genai_errors.ClientError(
        401,
        {"error": {"code": 401, "message": "API key not valid. Please pass a valid API key.", "status": "UNAUTHENTICATED"}},
    )


def test_photo_result_surfaces_fallback_reason(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.workflow import run_verify_photo

    monkeypatch.setenv("GEMINI_API_KEY", FAKE_KEY)
    with patch("google.genai.Client", return_value=_client_raising(_unauthenticated())):
        res = run_verify_photo(artifact_id="FIX-01", receiving_bay="Bay A", mode="hybrid", project_id="indus_dc1")

    assert res.mode_used == "offline_fallback"
    assert res.fallback_reason is not None
    assert "401" in res.fallback_reason and "UNAUTHENTICATED" in res.fallback_reason
    assert FAKE_KEY not in res.fallback_reason
    # The deterministic verdict is unchanged by the failed model call.
    assert res.verdict == "MATCH"
    assert res.estimated_cost_usd == 0.0


def test_photo_fallback_reason_redacts_key_echoed_by_exception(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.workflow import run_verify_photo

    monkeypatch.setenv("GEMINI_API_KEY", FAKE_KEY)
    leaky = RuntimeError(f"transport failed for key={FAKE_KEY}")
    with patch("google.genai.Client", return_value=_client_raising(leaky)):
        res = run_verify_photo(artifact_id="FIX-01", receiving_bay="Bay A", mode="hybrid", project_id="indus_dc1")

    assert res.fallback_reason is not None
    assert FAKE_KEY not in res.fallback_reason
    assert "RuntimeError" in res.fallback_reason


def test_photo_offline_mode_has_no_fallback_reason() -> None:
    from app.workflow import run_verify_photo

    res = run_verify_photo(artifact_id="FIX-01", receiving_bay="Bay A", mode="offline", project_id="indus_dc1")
    assert res.mode_used == "offline"
    assert res.fallback_reason is None


def test_photo_hybrid_without_key_names_missing_key() -> None:
    from app.workflow import run_verify_photo

    res = run_verify_photo(artifact_id="FIX-01", receiving_bay="Bay A", mode="hybrid", project_id="indus_dc1")
    assert res.mode_used == "offline_fallback"
    assert res.fallback_reason is not None and "GEMINI_API_KEY" in res.fallback_reason


def test_audio_result_surfaces_fallback_reason(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.workflow import run_verify_audio

    monkeypatch.setenv("GEMINI_API_KEY", FAKE_KEY)
    with patch("google.genai.Client", return_value=_client_raising(_unauthenticated())):
        res = run_verify_audio(
            artifact_id="FIX-09",
            zone_id="Zone-GenYard",
            synthetic_speaker_role="ROLE-SUPT-01",
            mode="hybrid",
            project_id="indus_dc1",
        )

    assert res.mode_used == "offline_fallback"
    assert res.fallback_reason is not None and "401" in res.fallback_reason
    assert FAKE_KEY not in res.fallback_reason
    assert all(FAKE_KEY not in c.quote for c in res.citations)
    # Offline transcript still yields the cited decision.
    assert res.decisions


def test_rest_verify_photo_exposes_fallback_reason(api_client, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", FAKE_KEY)
    with patch("google.genai.Client", return_value=_client_raising(_unauthenticated())):
        resp = api_client.post(
            "/api/verify-photo",
            json={"fixture_id": "FIX-01", "receiving_bay": "Bay A", "mode": "hybrid", "project_id": "indus_dc1"},
        )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["mode_used"] == "offline_fallback"
    assert "401" in body["fallback_reason"]
    assert FAKE_KEY not in resp.text
