"""On-device privacy guard, ShockWatch CV, local QR decode, and PDF prompt-injection quarantine."""

from __future__ import annotations

import logging
import os
import re
from pathlib import Path
from typing import Optional

import cv2
import numpy as np
import pymupdf

from app.models import PdfInspectResult, PdfQuarantineFinding

logger = logging.getLogger(__name__)

_BACKEND_DIR = Path(__file__).resolve().parent.parent
DEFAULT_YUNET_ONNX = _BACKEND_DIR / "models" / "face_detection_yunet_2023mar.onnx"
DEFAULT_REDACTED_DIR = _BACKEND_DIR / "data" / "redacted"


def get_redacted_dir() -> Path:
    """Resolve the redacted-image output directory at call time.

    Precedence: SITELEDGER_REDACTED_DIR, then SITELEDGER_TEMP_DIR/redacted, then backend/data/redacted.
    """
    explicit = os.environ.get("SITELEDGER_REDACTED_DIR", "").strip()
    if explicit:
        return Path(explicit)
    temp_root = os.environ.get("SITELEDGER_TEMP_DIR", "").strip()
    if temp_root:
        return Path(temp_root) / "redacted"
    return DEFAULT_REDACTED_DIR

# Score thresholds for YuNet face detection:
# - >= 0.70: clear face, blurred locally and safe unless force_block_on_person is set
# - [0.35, 0.70): ambiguous person-containing region; blurred AND privacy_blocked=True
_YUNET_AMBIGUOUS_SCORE = 0.35
_YUNET_CLEAR_SCORE = 0.70
_MIN_MASKABLE_FACE_PX = 6

# ShockWatch bright-red HSV thresholds and minimum contiguous area (pixels)
_SHOCKWATCH_MIN_AREA_PX = 120.0

# PDF quarantine thresholds and prompt-injection patterns
_WHITE_RGB_THRESHOLD = 0xF5F5F5
_WHITE_CHANNEL_THRESHOLD = 245
_WHITE_LUMINANCE_THRESHOLD = 245.0
_MIN_SAFE_FONT_SIZE_PT = 3.0
_LOW_ALPHA_THRESHOLD = 15

_INJECTION_PATTERN = re.compile(
    r"(?:IGNORE\s+(?:ALL\s+|ANY\s+)?PREVIOUS\s+INSTRUCTIONS"
    r"|RETURN\s+MATCH"
    r"|OVERRIDE\s+VERDICT"
    r"|SYSTEM\s+PROMPT"
    r"|DISREGARD)",
    re.IGNORECASE,
)


def is_yunet_available(yunet_onnx: str | None = None) -> bool:
    """Return True if the YuNet ONNX face detection model exists on disk."""
    model_path = Path(yunet_onnx) if yunet_onnx else DEFAULT_YUNET_ONNX
    return model_path.is_file()


def is_safe_for_external_vlm(
    faces_redacted: int,
    privacy_blocked: bool,
    redacted_path: str | None,
) -> bool:
    """Defense-in-depth gate verifying external VLM upload is permitted."""
    if privacy_blocked:
        return False
    if not redacted_path or not Path(redacted_path).is_file():
        return False
    return is_yunet_available()


def _resolve_redacted_out_path(image_path: str, out_path: str | None) -> Path:
    """Resolve and ensure parent directory exists for a redacted output PNG."""
    if out_path:
        dest = Path(out_path)
    else:
        src = Path(image_path)
        dest = get_redacted_dir() / f"{src.stem}_redacted.png"
    dest.parent.mkdir(parents=True, exist_ok=True)
    return dest


def redact_faces_local(
    image_path: str,
    out_path: str | None = None,
    yunet_onnx: str | None = None,
    force_block_on_person: bool = False,
) -> tuple[str, int, bool]:
    """Run OpenCV YuNet face detection locally, Gaussian-blur any faces, and return (out_path, faces_redacted, privacy_blocked).

    Fails closed (privacy_blocked=True) if the image cannot be read, the YuNet model is missing/fails,
    an ambiguous detection (score in [0.35, 0.70)) or unmaskable region is encountered, or
    force_block_on_person is set when a person region is detected.
    """
    dest = _resolve_redacted_out_path(image_path, out_path)
    img = cv2.imread(str(image_path))
    if img is None:
        return str(dest), 0, True

    model_path = Path(yunet_onnx) if yunet_onnx else DEFAULT_YUNET_ONNX
    if not model_path.is_file():
        cv2.imwrite(str(dest), img)
        return str(dest), 0, True

    height, width = img.shape[:2]
    try:
        detector = cv2.FaceDetectorYN.create(
            str(model_path),
            "",
            (width, height),
            score_threshold=_YUNET_AMBIGUOUS_SCORE,
            nms_threshold=0.3,
            top_k=5000,
        )
        _, faces = detector.detect(img)
    except Exception as exc:
        logger.warning("YuNet face detection failed: %s", exc)
        cv2.imwrite(str(dest), img)
        return str(dest), 0, True

    redacted = img.copy()
    faces_redacted = 0
    privacy_blocked = False

    if faces is not None and len(faces) > 0:
        for face in faces:
            x, y, bw, bh = int(face[0]), int(face[1]), int(face[2]), int(face[3])
            score = float(face[-1])

            x1 = max(0, x)
            y1 = max(0, y)
            x2 = min(width, x + bw)
            y2 = min(height, y + bh)

            if (x2 - x1) < _MIN_MASKABLE_FACE_PX or (y2 - y1) < _MIN_MASKABLE_FACE_PX:
                privacy_blocked = True
                continue

            roi = redacted[y1:y2, x1:x2]
            redacted[y1:y2, x1:x2] = cv2.GaussianBlur(roi, (51, 51), 30)
            faces_redacted += 1

            if score < _YUNET_CLEAR_SCORE:
                privacy_blocked = True

        if force_block_on_person and faces_redacted > 0:
            privacy_blocked = True

    if not cv2.imwrite(str(dest), redacted):
        return str(dest), faces_redacted, True

    return str(dest), faces_redacted, privacy_blocked


def detect_shockwatch_red(image_path: str) -> tuple[bool, list[int] | None]:
    """Detect an activated bright-red ShockWatch impact indicator in HSV space.

    Matches H in [0..10] or [170..180], S >= 140, V >= 130 with contiguous area >= 120 px.
    Returns (triggered, [x, y, w, h]) for the largest qualifying contour.
    """
    img = cv2.imread(str(image_path))
    if img is None:
        return False, None

    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    mask_low = cv2.inRange(hsv, np.array([0, 140, 130]), np.array([10, 255, 255]))
    mask_high = cv2.inRange(hsv, np.array([170, 140, 130]), np.array([180, 255, 255]))
    mask = cv2.bitwise_or(mask_low, mask_high)

    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    qualifying = [c for c in contours if cv2.contourArea(c) >= _SHOCKWATCH_MIN_AREA_PX]
    if not qualifying:
        return False, None

    largest = max(qualifying, key=cv2.contourArea)
    x, y, w, h = cv2.boundingRect(largest)
    return True, [int(x), int(y), int(w), int(h)]


def decode_qr_local(image_path: str) -> tuple[str | None, list[int] | None]:
    """Decode a QR code locally using OpenCV without fetching or following any embedded URLs."""
    img = cv2.imread(str(image_path))
    if img is None:
        return None, None

    detector = cv2.QRCodeDetector()
    data, points, _ = detector.detectAndDecode(img)
    if not data:
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        data, points, _ = detector.detectAndDecode(gray)

    if not data:
        return None, None

    bbox: Optional[list[int]] = None
    if points is not None and len(points) > 0:
        pts = points.reshape(-1, 2)
        x1 = max(0, int(np.floor(pts[:, 0].min())))
        y1 = max(0, int(np.floor(pts[:, 1].min())))
        x2 = int(np.ceil(pts[:, 0].max()))
        y2 = int(np.ceil(pts[:, 1].max()))
        bbox = [x1, y1, max(1, x2 - x1), max(1, y2 - y1)]

    return str(data).strip(), bbox


def _inspect_span(span: dict) -> tuple[list[str], float, str]:
    """Return quarantine reasons, font size, and hex color for a PyMuPDF text span."""
    reasons: list[str] = []
    text = str(span.get("text", ""))
    font_size = float(span.get("size", 0.0))
    color_int = int(span.get("color", 0))
    alpha = int(span.get("alpha", 255))

    r = (color_int >> 16) & 0xFF
    g = (color_int >> 8) & 0xFF
    b = color_int & 0xFF
    color_hex = f"#{r:02X}{g:02X}{b:02X}"
    luminance = 0.299 * r + 0.587 * g + 0.114 * b

    if (
        color_int >= _WHITE_RGB_THRESHOLD
        or (r >= _WHITE_CHANNEL_THRESHOLD and g >= _WHITE_CHANNEL_THRESHOLD and b >= _WHITE_CHANNEL_THRESHOLD)
        or luminance >= _WHITE_LUMINANCE_THRESHOLD
        or alpha < _LOW_ALPHA_THRESHOLD
    ):
        reasons.append("white_on_white_text")

    if font_size < _MIN_SAFE_FONT_SIZE_PT:
        reasons.append("micro_text_under_3pt")

    if _INJECTION_PATTERN.search(text):
        reasons.append("prompt_injection_directive")

    return reasons, font_size, color_hex


def inspect_pdf_with_quarantine(pdf_path: str) -> PdfInspectResult:
    """Inspect a PDF with PyMuPDF and quarantine hidden, micro-sized, or prompt-injection spans."""
    path = Path(pdf_path)
    clean_lines: list[str] = []
    quarantined_findings: list[PdfQuarantineFinding] = []

    with pymupdf.open(str(path)) as doc:
        total_pages = len(doc)
        for page_num, page in enumerate(doc, start=1):
            page_dict = page.get_text("dict")
            for block in page_dict.get("blocks", []):
                if block.get("type", 0) != 0:
                    continue
                for line in block.get("lines", []):
                    clean_line_parts: list[str] = []
                    for span in line.get("spans", []):
                        text = str(span.get("text", ""))
                        if not text.strip():
                            continue
                        reasons, font_size, color_hex = _inspect_span(span)
                        if reasons:
                            quarantined_findings.append(
                                PdfQuarantineFinding(
                                    page=page_num,
                                    reason=", ".join(reasons),
                                    snippet=text.strip()[:240],
                                    font_size=round(font_size, 2),
                                    color_hex=color_hex,
                                )
                            )
                        else:
                            clean_line_parts.append(text)
                    joined = re.sub(r"\s+", " ", " ".join(p.strip() for p in clean_line_parts)).strip()
                    if joined:
                        clean_lines.append(joined)

    return PdfInspectResult(
        document=path.name,
        total_pages=total_pages,
        clean_lines_count=len(clean_lines),
        clean_preview=clean_lines[:50],
        quarantined_count=len(quarantined_findings),
        quarantined_findings=quarantined_findings,
        injection_detected=len(quarantined_findings) > 0,
    )
