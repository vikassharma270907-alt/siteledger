"""Offline deterministic (RapidOCR/QR/transcript) and gated Gemini multimodal extractors."""

from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
from pathlib import Path
from typing import Any, Optional

from google import genai
from google.genai import types
from rapidocr_onnxruntime import RapidOCR

from app.models import (
    Citation,
    ExtractedAudioEvidence,
    ExtractedLabelEvidence,
    SiteWalkDecision,
)
from app.privacy import (
    decode_qr_local,
    detect_shockwatch_red,
    is_safe_for_external_vlm,
    redact_faces_local,
)

logger = logging.getLogger(__name__)

_RAPIDOCR_LOCK = threading.Lock()
_RAPIDOCR_INSTANCE: Optional[RapidOCR] = None

# Pricing for cost estimation ($0.75 / 1M input tokens, $3.75 / 1M output tokens)
_INPUT_COST_PER_TOKEN = 0.75 / 1_000_000.0
_OUTPUT_COST_PER_TOKEN = 3.75 / 1_000_000.0

# Label field regexes
_PO_LINE_RE = re.compile(
    r"(?:\bP[O0]\s*[:\-]\s*)?\b(P[O0]-\d{4}-[A-Z0-9]{2,12})\b",
    re.IGNORECASE,
)
_PART_TAG_RE = re.compile(
    r"\b(?:TAG|PART(?:\s+TAG)?|MODEL)\s*[:\-]\s*([A-Z0-9][A-Z0-9\-]{1,24})\b",
    re.IGNORECASE,
)
_REV_RE = re.compile(
    r"\b(?:REV|REVISION)\s*[:\-]\s*(?:Rev\s*)?([A-Z0-9]{1,6})\b",
    re.IGNORECASE,
)
_BAY_RE = re.compile(
    r"\b(?:BAY|RECEIVING\s+BAY|DOCK)\s*[:\-]\s*(?:Bay\s*)?([A-Z0-9]{1,8})\b",
    re.IGNORECASE,
)
_QTY_RE = re.compile(
    r"\b(?:QTY|QUANTITY)\s*[:\-]\s*(\d+)\b",
    re.IGNORECASE,
)


def _get_gemini_model() -> str:
    """Read Gemini model from GEMINI_MODEL env var, defaulting to gemini-3.8-flash."""
    return os.environ.get("GEMINI_MODEL", "gemini-3.8-flash").strip() or "gemini-3.8-flash"


_MAX_ERROR_DETAIL_CHARS = 240


def summarize_model_error(exc: Exception) -> str:
    """Return a short, key-free description of a failed model call for user-visible fallbacks.

    google-genai APIError subclasses carry code/status/message; anything else is reduced to its
    type and a truncated message. Any configured API key echoed by the exception is redacted.
    """
    code = getattr(exc, "code", None)
    status = getattr(exc, "status", None)
    message = getattr(exc, "message", None)
    if isinstance(code, int) and (status or message):
        text = f"Gemini API error {code} {status or ''}".rstrip()
        if message:
            text = f"{text}: {message}"
    else:
        text = f"{type(exc).__name__}: {exc}"
    for env_name in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
        secret = os.environ.get(env_name, "").strip()
        if secret:
            text = text.replace(secret, "[redacted]")
    if len(text) > _MAX_ERROR_DETAIL_CHARS:
        text = text[: _MAX_ERROR_DETAIL_CHARS - 1] + "…"
    return text


def _rapidocr_thread_kwargs() -> dict[str, int]:
    """Optional ONNX Runtime thread cap from SITELEDGER_OCR_THREADS (e.g. 1 on a 0.1-CPU host)."""
    raw = os.environ.get("SITELEDGER_OCR_THREADS", "").strip()
    if not raw.isdigit() or int(raw) < 1:
        return {}
    threads = int(raw)
    return {"intra_op_num_threads": threads, "inter_op_num_threads": threads}


def get_rapidocr() -> RapidOCR:
    """Return a thread-safe cached singleton RapidOCR instance."""
    global _RAPIDOCR_INSTANCE
    if _RAPIDOCR_INSTANCE is None:
        with _RAPIDOCR_LOCK:
            if _RAPIDOCR_INSTANCE is None:
                _RAPIDOCR_INSTANCE = RapidOCR(**_rapidocr_thread_kwargs())
    return _RAPIDOCR_INSTANCE


def is_rapidocr_available() -> bool:
    """Return True if RapidOCR can be initialized cleanly."""
    try:
        return get_rapidocr() is not None
    except Exception as exc:
        logger.warning("RapidOCR unavailable: %s", exc)
        return False


def _polygon_to_bbox(poly: Any) -> Optional[list[int]]:
    """Convert a 4-point OCR polygon into [x, y, w, h] pixel coordinates."""
    try:
        xs = [float(pt[0]) for pt in poly]
        ys = [float(pt[1]) for pt in poly]
        x1 = max(0, int(min(xs)))
        y1 = max(0, int(min(ys)))
        x2 = int(max(xs))
        y2 = int(max(ys))
        return [x1, y1, max(1, x2 - x1), max(1, y2 - y1)]
    except Exception:
        return None


def _normalize_po(raw_po: str) -> str:
    """Normalize common PO/P0 prefix OCR typos without inventing PO numbers."""
    cleaned = raw_po.strip().upper()
    if cleaned.startswith("P0-"):
        cleaned = "PO-" + cleaned[3:]
    return cleaned


def _parse_qr_payload(qr_data: str) -> dict[str, Any]:
    """Parse structured pipe-delimited QR payload (PO|TAG|REV|QTY|BAY) without following URLs."""
    parsed: dict[str, Any] = {}
    if qr_data.lower().startswith(("http://", "https://")):
        return parsed

    parts = [p.strip() for p in qr_data.split("|")]
    if len(parts) >= 5:
        if _PO_LINE_RE.search(parts[0]):
            parsed["po_number"] = _normalize_po(parts[0])
        if parts[1]:
            parsed["part_tag"] = parts[1].upper()
        if parts[2]:
            rev_val = re.sub(r"^rev\s*", "", parts[2], flags=re.IGNORECASE).strip()
            if rev_val:
                parsed["revision"] = f"Rev {rev_val.upper()}"
        if parts[3].isdigit():
            parsed["declared_qty"] = int(parts[3])
        if parts[4]:
            bay_val = re.sub(r"^bay\s*", "", parts[4], flags=re.IGNORECASE).strip()
            if bay_val:
                parsed["receiving_bay"] = f"Bay {bay_val.upper()}"
    return parsed


def extract_label_offline(
    image_path: str,
    document_id: str,
) -> tuple[ExtractedLabelEvidence, list[int], float, list[Citation], bool]:
    """Extract delivery label fields offline using RapidOCR and local OpenCV QR decoding.

    Preserves every QTY integer occurrence into qty_readings without guessing on conflicts.
    Returns (evidence, qty_readings, mean_conf, citations, qr_decoded).
    """
    qr_data, qr_bbox = decode_qr_local(image_path)
    qr_decoded = qr_data is not None

    citations: list[Citation] = []
    verbatim_quotes: list[str] = []
    confs: list[float] = []

    if qr_data is not None:
        citations.append(
            Citation(
                kind="qr_code",
                document=document_id,
                quote=qr_data,
                bbox=qr_bbox,
            )
        )
        verbatim_quotes.append(f"QR: {qr_data}")

    ocr_lines: list[str] = []
    try:
        ocr = get_rapidocr()
        ocr_result, _ = ocr(str(image_path))
    except Exception as exc:
        logger.warning("RapidOCR failed on %s: %s", image_path, exc)
        ocr_result = None

    if ocr_result:
        for item in ocr_result:
            if not item or len(item) < 3:
                continue
            poly, text, conf = item[0], str(item[1]).strip(), float(item[2])
            if not text:
                continue
            bbox = _polygon_to_bbox(poly)
            ocr_lines.append(text)
            verbatim_quotes.append(text)
            confs.append(conf)
            citations.append(
                Citation(
                    kind="label_ocr",
                    document=document_id,
                    quote=text,
                    bbox=bbox,
                )
            )

    po_number: Optional[str] = None
    part_tag: Optional[str] = None
    revision: Optional[str] = None
    receiving_bay: Optional[str] = None
    qty_readings: list[int] = []

    # Parse QR payload first as high-integrity structured evidence when present
    if qr_data:
        qr_fields = _parse_qr_payload(qr_data)
        po_number = qr_fields.get("po_number")
        part_tag = qr_fields.get("part_tag")
        revision = qr_fields.get("revision")
        receiving_bay = qr_fields.get("receiving_bay")
        if "declared_qty" in qr_fields:
            qty_readings.append(qr_fields["declared_qty"])

    for line in ocr_lines:
        if po_number is None:
            po_match = _PO_LINE_RE.search(line)
            if po_match:
                po_number = _normalize_po(po_match.group(1))

        if part_tag is None:
            tag_match = _PART_TAG_RE.search(line)
            if tag_match:
                part_tag = tag_match.group(1).strip().upper()

        if revision is None:
            rev_match = _REV_RE.search(line)
            if rev_match:
                revision = f"Rev {rev_match.group(1).strip().upper()}"

        if receiving_bay is None:
            bay_match = _BAY_RE.search(line)
            if bay_match:
                receiving_bay = f"Bay {bay_match.group(1).strip().upper()}"

        for qty_match in _QTY_RE.finditer(line):
            val = int(qty_match.group(1))
            if qr_decoded and qty_readings == [val]:
                continue
            qty_readings.append(val)

    unique_qtys = list(dict.fromkeys(qty_readings))
    declared_qty = unique_qtys[0] if len(unique_qtys) == 1 else None

    if confs:
        mean_conf = float(sum(confs) / len(confs))
    elif qr_decoded:
        mean_conf = 0.98
    else:
        mean_conf = 0.0

    evidence = ExtractedLabelEvidence(
        po_number=po_number,
        part_tag=part_tag,
        revision=revision,
        declared_qty=declared_qty,
        receiving_bay=receiving_bay,
        verbatim_quotes=verbatim_quotes,
    )
    return evidence, qty_readings, round(mean_conf, 4), citations, qr_decoded


def _compute_gemini_cost(response: Any) -> float:
    """Compute estimated USD cost from Gemini response usage metadata."""
    usage = getattr(response, "usage_metadata", None)
    if usage is None:
        return 0.0
    in_tokens = int(getattr(usage, "prompt_token_count", 0) or 0)
    out_tokens = int(getattr(usage, "candidates_token_count", 0) or 0)
    return round(in_tokens * _INPUT_COST_PER_TOKEN + out_tokens * _OUTPUT_COST_PER_TOKEN, 6)


def extract_label_gemini(
    redacted_path: str,
    privacy_blocked: bool,
) -> tuple[ExtractedLabelEvidence | None, float, str | None]:
    """Call Gemini multimodal model on a locally redacted image to extract label JSON candidates.

    Refuses any network call when privacy_blocked is True or GEMINI_API_KEY is unset.
    On API failure, returns (None, 0.0, 'Visible fallback to offline OCR: <reason>').
    """
    if privacy_blocked:
        return (
            None,
            0.0,
            "Privacy guard blocked external VLM call (unredacted or ambiguous person region)",
        )

    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        return None, 0.0, "GEMINI_API_KEY unset; using offline deterministic OCR"

    if not is_safe_for_external_vlm(0, privacy_blocked, redacted_path):
        return (
            None,
            0.0,
            "Privacy guard blocked external VLM call (redacted image or YuNet check unavailable)",
        )

    img_path = Path(redacted_path)
    mime_type = "image/jpeg" if img_path.suffix.lower() in {".jpg", ".jpeg"} else "image/png"
    prompt = (
        "Extract ONLY the exact verbatim delivery label fields visible in this equipment photo "
        "(po_number, part_tag, revision, declared_qty, receiving_bay, verbatim_quotes). "
        "Do NOT invent, guess, or infer missing or illegible fields; return null when absent or conflicting."
    )

    try:
        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(
            model=_get_gemini_model(),
            contents=[
                types.Part.from_bytes(data=img_path.read_bytes(), mime_type=mime_type),
                prompt,
            ],
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=ExtractedLabelEvidence,
                temperature=0.0,
            ),
        )
        cost = _compute_gemini_cost(response)
        parsed = getattr(response, "parsed", None)
        if isinstance(parsed, ExtractedLabelEvidence):
            evidence = parsed
        else:
            evidence = ExtractedLabelEvidence.model_validate_json(response.text)
        return evidence, cost, None
    except Exception as exc:
        return None, 0.0, f"Visible fallback to offline OCR: {summarize_model_error(exc)}"


def extract_label_pipeline(
    image_path: str,
    document_id: str,
    mode: str = "offline",
) -> dict[str, Any]:
    """Run privacy redaction first, then ShockWatch CV, offline OCR/QR, and optional gated Gemini VLM."""
    t0 = time.perf_counter()

    # 1. Local YuNet face detection and Gaussian blur MUST run before any external call.
    redacted_path, faces_redacted, privacy_blocked = redact_faces_local(image_path)

    # 2. Local ShockWatch HSV red detection.
    shockwatch_triggered, shockwatch_bbox = detect_shockwatch_red(image_path)

    # 3. Local deterministic OCR + QR extraction.
    ocr_source = redacted_path if Path(redacted_path).is_file() else image_path
    ocr_evidence, qty_readings, ocr_mean_conf, ocr_citations, qr_decoded = extract_label_offline(
        ocr_source,
        document_id,
    )
    if shockwatch_triggered:
        ocr_citations.append(
            Citation(
                kind="shockwatch_cv",
                document=document_id,
                quote="ShockWatch bright-red impact indicator triggered",
                bbox=shockwatch_bbox,
            )
        )

    vlm_evidence: Optional[ExtractedLabelEvidence] = None
    estimated_cost_usd = 0.0
    fallback_reason: Optional[str] = None
    mode_used = "offline"

    if mode == "hybrid":
        if privacy_blocked:
            fallback_reason = "Privacy guard blocked external VLM call; visible fallback to offline OCR"
            mode_used = "offline_fallback"
        elif not os.environ.get("GEMINI_API_KEY", "").strip():
            fallback_reason = "GEMINI_API_KEY unset; visible fallback to offline OCR"
            mode_used = "offline_fallback"
        else:
            vlm_evidence, estimated_cost_usd, fallback_reason = extract_label_gemini(
                redacted_path,
                privacy_blocked,
            )
            mode_used = "hybrid" if vlm_evidence is not None else "offline_fallback"

    latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    return {
        "redacted_path": redacted_path,
        "faces_redacted": faces_redacted,
        "privacy_blocked": privacy_blocked,
        "shockwatch_triggered": shockwatch_triggered,
        "shockwatch_bbox": shockwatch_bbox,
        "ocr_evidence": ocr_evidence,
        "qty_readings": qty_readings,
        "ocr_mean_conf": ocr_mean_conf,
        "ocr_citations": ocr_citations,
        "qr_decoded": qr_decoded,
        "vlm_evidence": vlm_evidence,
        "estimated_cost_usd": estimated_cost_usd,
        "mode_used": mode_used,
        "fallback_reason": fallback_reason,
        "latency_ms": latency_ms,
    }


def _format_audio_span(start_sec: float, end_sec: float) -> str:
    """Format seconds into '[MM:SS-MM:SS]' audio timestamp string."""
    s_min, s_rem = divmod(max(0, int(start_sec)), 60)
    e_min, e_rem = divmod(max(0, int(end_sec)), 60)
    return f"[{s_min:02d}:{s_rem:02d}-{e_min:02d}:{e_rem:02d}]"


def _load_offline_transcript(
    transcript_json_path: str | None,
    zone_id: str,
    speaker_role: str,
    document_id: str,
) -> tuple[list[SiteWalkDecision], list[Citation]]:
    """Load timestamped site-walk decisions and citations from a local transcript JSON file."""
    if not transcript_json_path or not Path(transcript_json_path).is_file():
        return [], []

    raw = json.loads(Path(transcript_json_path).read_text(encoding="utf-8"))
    if isinstance(raw, list):
        entries = raw
    elif isinstance(raw, dict):
        if isinstance(raw.get("entries"), list):
            entries = raw["entries"]
        elif isinstance(raw.get("segments"), list):
            entries = raw["segments"]
        elif isinstance(raw.get("decisions"), list):
            entries = raw["decisions"]
        elif "quote" in raw:
            entries = [raw]
        else:
            entries = []
    else:
        entries = []

    decisions: list[SiteWalkDecision] = []
    citations: list[Citation] = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        start_sec = float(entry.get("start_sec", 0.0))
        end_sec = float(entry.get("end_sec", 0.0))
        quote = str(entry.get("quote", "")).strip()
        if not quote:
            continue
        decision = SiteWalkDecision(
            quote=quote,
            start_sec=start_sec,
            end_sec=end_sec,
            target_po=entry.get("target_po"),
            material_id=entry.get("material_id"),
            conflict_type=str(entry.get("conflict_type", "DELAY")),
            estimated_delay_days=int(entry.get("estimated_delay_days", 0)),
        )
        decisions.append(decision)
        role_tag = entry.get("speaker_role") or speaker_role
        device_tag = entry.get("device_id") or zone_id
        citations.append(
            Citation(
                kind="audio_walk",
                document=document_id,
                quote=f"[{role_tag} / {device_tag}] {quote}",
                audio_timestamp=_format_audio_span(start_sec, end_sec),
            )
        )
    return decisions, citations


def extract_sitewalk_audio(
    audio_path: str,
    transcript_json_path: str | None,
    zone_id: str,
    speaker_role: str,
    mode: str = "offline",
    document_id: str = "FIX-09",
) -> tuple[list[SiteWalkDecision], list[Citation], str, float, float]:
    """Extract timestamped site-walk schedule conflict candidates offline or via Gemini audio.

    Returns (decisions, citations, mode_used, latency_ms, estimated_cost_usd).
    """
    t0 = time.perf_counter()
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()

    if mode == "hybrid" and api_key and Path(audio_path).is_file():
        prompt = (
            f"Analyze this synthetic construction site-walk audio from {zone_id} by {speaker_role}. "
            "Extract ONLY spoken schedule conflict decisions with exact timestamps, verbatim quotes, "
            "target_po, material_id, conflict_type, and estimated_delay_days into ExtractedAudioEvidence JSON."
        )
        try:
            client = genai.Client(api_key=api_key)
            response = client.models.generate_content(
                model=_get_gemini_model(),
                contents=[
                    types.Part.from_bytes(
                        data=Path(audio_path).read_bytes(),
                        mime_type="audio/wav",
                    ),
                    prompt,
                ],
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=ExtractedAudioEvidence,
                    temperature=0.0,
                ),
            )
            cost = _compute_gemini_cost(response)
            parsed = getattr(response, "parsed", None)
            if isinstance(parsed, ExtractedAudioEvidence):
                extracted = parsed
            else:
                extracted = ExtractedAudioEvidence.model_validate_json(response.text)

            citations = [
                Citation(
                    kind="audio_walk",
                    document=document_id,
                    quote=f"[{speaker_role} / {zone_id}] {d.quote}",
                    audio_timestamp=_format_audio_span(d.start_sec, d.end_sec),
                )
                for d in extracted.decisions
            ]
            latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            return extracted.decisions, citations, "hybrid", latency_ms, cost
        except Exception as exc:
            reason = summarize_model_error(exc)
            logger.warning("Gemini audio failed, falling back visibly to offline transcript: %s", reason)
            decisions, citations = _load_offline_transcript(
                transcript_json_path,
                zone_id,
                speaker_role,
                document_id,
            )
            citations.append(
                Citation(
                    kind="fallback_notice",
                    document=document_id,
                    quote=f"Visible fallback to offline transcript: {reason}",
                )
            )
            latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            return decisions, citations, "offline_fallback", latency_ms, 0.0

    decisions, citations = _load_offline_transcript(
        transcript_json_path,
        zone_id,
        speaker_role,
        document_id,
    )
    mode_used = "offline_fallback" if (mode == "hybrid" and not api_key) else "offline"
    if mode_used == "offline_fallback":
        citations.append(
            Citation(
                kind="fallback_notice",
                document=document_id,
                quote="GEMINI_API_KEY unset; visible fallback to offline synchronized transcript",
            )
        )
    latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    return decisions, citations, mode_used, latency_ms, 0.0
