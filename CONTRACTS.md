# SiteLedger API & MCP Contracts (`schema_version = "1.0"`)

All endpoints and MCP tools share the exact same deterministic Python domain engine (`backend/app/cpm_engine.py`, `backend/app/verifier.py`, `backend/app/workflow.py`) and Pydantic v2 models (`backend/app/models.py`). All responses carry `schema_version: "1.0"` and `synthetic: true`.

---

## 1. Non-Negotiable Contract Rules

1. **Opaque IDs Only:** MCP tools accept opaque `artifact_id` / `fixture_id` strings registered in the local artifact registry (`backend/data/fixtures/` and uploaded media registry), NEVER raw filesystem paths or arbitrary URLs.
2. **Offline Deterministic Mode (`$0.00/run`):** Whenever `mode="offline"` or `GEMINI_API_KEY` is unset, extraction runs locally via YuNet + RapidOCR / PyMuPDF / synchronized transcript JSON with `estimated_cost_usd = 0.0`. When `mode="hybrid"` is requested but the model call does not run (privacy block, missing key, or API error), `DeliveryVerificationResult` and `SiteWalkResult` report `mode_used = "offline_fallback"` and a `fallback_reason` string (API key redacted); `fallback_reason` is `null` otherwise.
3. **Privacy Guard:** OpenCV `cv2.FaceDetectorYN` (YuNet) always runs on images before any external API call. Detected face regions are Gaussian-blurred locally (`faces_redacted >= 0`), and `privacy_blocked = True` blocks external network VLM calls whenever an unredacted or ambiguous person region is flagged.
4. **Trusted Approver Identity:** `approver_id` is NEVER accepted from an LLM or unauthenticated model argument; it is always resolved server-side from local session/config (`SITELEDGER_APPROVER_ID`, default `"SUPT-INDUS-01"`).
5. **Advisory Posture & Idempotency:** All NCR/RFI records are local simulated drafts. Side effects run strictly downstream of LangGraph `interrupt()` and commit once per `idempotency_key` inside a SHA-256 hash-chained SQLite WAL audit table (`INSERT OR IGNORE`, rejecting payload mismatches on duplicate keys).

---

## 2. REST API Endpoints (FastAPI at `http://localhost:8000`)

| Method & Path | Request Payload | Response Model | Notes |
|---|---|---|---|
| `GET /api/health` | — | JSON health object | Returns `status`, `schema_version`, `synthetic`, `yunet_available`, `rapidocr_available`, `gemini_key_present`, `baseline_handover_day` |
| `GET /api/baseline` | Query: `project_id="indus_dc1"` | JSON baseline bundle | Returns `activities` (`ActivityBar[]`), `materials`, `critical_path`, `baseline_handover_day`, `daily_delay_cost_usd`, `assumption_source`, `risk_radar` |
| `GET /api/fixtures` | — | `{"items": FixtureSummary[]}` | Lists `FIX-01`..`FIX-10`, PDFs (`SPEC-POISON`, CSI PDFs), and audio fixtures |
| `POST /api/verify-photo` | Multipart `file` OR form/JSON `fixture_id`, `receiving_bay`, `mode`, `project_id` | `DeliveryVerificationResult` | Creates paused LangGraph checkpoint (`thread_id`) when `needs_human=True` |
| `POST /api/verify-audio` | Multipart `file` OR form/JSON `fixture_id`, `zone_id`, `synthetic_speaker_role`, `mode`, `project_id` | `SiteWalkResult` | Extracts timestamped quotes & runs CPM cascades; pauses via `interrupt()` before draft RFIs |
| `POST /api/simulate-cascade` | JSON `{"project_id": "indus_dc1", "material_id": str, "extra_delay_days": int, "daily_delay_cost_usd": float}` | `CascadeResult` | Read-only deterministic CPM math; immutable baseline |
| `GET /api/risk-radar` | Query: `project_id="indus_dc1"`, `top_k=8` | `RiskRadarResponse` | Binary-search breaking points + `RiskScore = (1 - confidence) * (100 / bp)` |
| `GET /api/catch-by` | Query: `project_id="indus_dc1"`, optional `as_of_day` | `CatchByPlanResponse` | Catch-by day = latest start of first consuming activity - recorded fix time (`backend/data/assumptions/catch_by.json`); statuses `IN_TIME`, `GATE_TOO_LATE`, `WINDOW_CLOSED`, `NO_FIX_DATA` |
| `GET /api/approvals` | — | `{"items": PendingApprovalItem[]}` | Lists paused and decided LangGraph checkpoints |
| `POST /api/approve` | JSON `{"thread_id": str, "decision": "approve"\|"edit"\|"reject", "notes": str}` | `ApprovalResult` | Resumes `Command(resume=...)`; derives `approver_id` locally |
| `GET /api/audit-trail` | — | `AuditTrailResponse` | Full SHA-256 hash-chained log + `chain_verified` bool |
| `POST /api/inspect-pdf` | Multipart `file` OR JSON `{"fixture_id": str}` | `PdfInspectResult` | PyMuPDF parser quarantining white-on-white, `<3pt`, and regex prompt injections |
| `GET /api/media/{media_id}` | Path `media_id` | Binary image/audio/pdf | Safe lookup against registered artifact/redacted IDs (`404` if unknown) |

---

## 3. Official MCP Python SDK v2.3+ Tools (`backend/app/mcp_server.py`)

Server: `mcp = MCPServer("SiteLedger")`
Mounted at `/mcp` via `mcp.streamable_http_app(streamable_http_path="/")` inside FastAPI `lifespan` (`async with mcp.session_manager.run():`) with `CORSMiddleware(..., expose_headers=["Mcp-Session-Id"])`, and runnable directly over `stdio` via `mcp.run()`.

| Tool Name | Arguments | Return Annotation (`outputSchema`) | Human Gate |
|---|---|---|---|
| `verify_delivery_photo` | `artifact_id: str, receiving_bay: str = "Bay A", mode: Literal["hybrid", "offline"] = "offline", project_id: str = "indus_dc1"` | `DeliveryVerificationResult` | Pauses via `interrupt()` if `needs_human=True` |
| `extract_sitewalk_decisions` | `artifact_id: str, zone_id: str = "Zone-GenYard", synthetic_speaker_role: str = "ROLE-SUPT-01", mode: Literal["hybrid", "offline"] = "offline", project_id: str = "indus_dc1"` | `SiteWalkResult` | Always pauses (`needs_human=True`) |
| `simulate_delay_cascade` | `material_id: str, extra_delay_days: int, daily_delay_cost_usd: float = 180000.0, project_id: str = "indus_dc1"` | `CascadeResult` | Read-only deterministic math |
| `get_risk_radar` | `project_id: str = "indus_dc1", top_k: int = 8` | `RiskRadarResponse` | Read-only deterministic math |
| `plan_catch_by_dates` | `project_id: str = "indus_dc1", as_of_day: int \| None = None` | `CatchByPlanResponse` | Read-only deterministic math; `needs_human=true` on every status except `IN_TIME` |
| `approve_escalation_action` | `thread_id: str, decision: Literal["approve", "reject", "edit"], notes: str = ""` | `ApprovalResult` | Resumes paused LangGraph checkpoint via `Command(resume=...)` |

---

## 4. Confidence & Verdict Policy

```text
Confidence = clip(w_tier * (0.4 + 0.6 * a_cross) * (0.5 + 0.5 * c_fields), 0.0, 0.99)
```

- `w_tier`: QR/barcode `0.98`, dual OCR+VLM `0.94`, offline OCR `0.85`, timestamped audio `0.84`, degraded VLM `0.72`, unconfirmed `0.50`.
- Force `needs_human = True` whenever `confidence < 0.78`, `verdict != "MATCH"`, or `shockwatch_triggered = True`.
- Multiple conflicting values for a required field (e.g., `QTY: 9` and `QTY: 12` on `FIX-04`) MUST preserve all candidates and emit `verdict = "REVIEW"` with `confidence < 0.78`.
- Low-contrast/glare degradation (e.g., `FIX-05`) MUST drop confidence below `0.78` and emit `verdict = "REVIEW"`.
- Unrecognized PO / part tag (`FIX-06`) MUST emit `verdict = "UNMATCHED"` with `confidence < 0.78`.
- ShockWatch red trigger (`FIX-10`) MUST set `shockwatch_triggered = True`, force `verdict = "HOLD"` (or `"REVIEW"`), and set `needs_human = True`.

### Measured offline values (`mode="offline"`, fixture default bay)

These are the scores the offline pipeline produces today, pinned by `backend/tests/test_verifier_cases.py`. Hybrid mode can raise the tier to dual OCR+VLM (`0.94`) only when a Gemini call succeeds; when it does not, the result reports `mode_used="offline_fallback"` and a `fallback_reason`, and the offline scores below apply.

| Fixture | Verdict | Confidence | `w_tier` / `a_cross` / `c_fields` |
|---|---|---|---|
| `FIX-01` clean switchgear | `MATCH` | `0.85` | 0.85 / 1.00 / 1.00 |
| `FIX-02` superseded Rev B | `HOLD` | `0.799` | 0.85 / 0.90 / 1.00 |
| `FIX-03` busway short-ship, wrong bay | `HOLD` | `0.799` | 0.85 / 0.90 / 1.00 |
| `FIX-04` conflicting quantity | `REVIEW` | `0.5695` | 0.85 / 0.45 / 1.00 |
| `FIX-05` glare, unreadable | `REVIEW` | `0.144`* | 0.72 / 0.00 / 0.00 |
| `FIX-06` unknown vendor tag | `UNMATCHED` | `0.2` | 0.50 / 0.00 / 1.00 |
| `FIX-07` QR-coded UPS | `MATCH` | `0.98` | 0.98 / 1.00 / 1.00 |
| `FIX-08` hold-out chiller, Rev C vs D | `HOLD` | `0.799` | 0.85 / 0.90 / 1.00 |
| `FIX-10` ShockWatch red | `HOLD` | `0.799` | 0.85 / 0.90 / 1.00 |

\* `FIX-05` depends on how much the OCR engine reads from the degraded label (0 text boxes on the development machine), so the test asserts only `< 0.78`.

---

## 5. Stage-0 Result contract (`contracts/result.schema.json`)

`backend/app/result_contract.py` emits Draft 2020-12 `Result` envelopes for the Stage-0 dataset in `fixtures/` (`DEMO-DC7`, cases `F01`–`F08`, six dated scenarios). It is a conformance surface, separate from the operational `indus_dc1` API above, and is not mounted on REST or MCP.

- `verify_delivery` resolves the exact PO number and line (leading zeroes preserved), the approval effective on `as_of_day`, and the shipment asset record linking the label to the line. Precedence: missing or ambiguous identity → `REVIEW`; legible PO line absent from the snapshot → `UNMATCHED`; any missing, ambiguous or contradicted required value → `REVIEW`; a verified discrepancy → `HOLD`; otherwise `MATCH`. Impact stays `unavailable` (`NO_DATED_SCENARIO`) unless a matching dated scenario is selected.
- `simulate_schedule_impact` runs `cpm_engine.solve_cpm` on the handover's ancestor subgraph and reports integer-cent economics, tie-preserving controlling activities and source anchors for every scenario, quote and cost assumption it uses.
- Confidence uses the same formula: offline OCR tier when the line resolves, unconfirmed tier otherwise; `a_cross` is the weakest per-field agreement (`1 / distinct values` across label candidates and the linked shipment record); `c_fields` is the share of required label fields read.
- `backend/tests/test_result_contract.py` validates every envelope against the schema, checks the runtime referential rules from `contracts/README.md` (unique source IDs, every reference resolves, project records cite the active snapshot) and compares verdicts, reason codes and scenario arithmetic with `fixtures/delivery_cases.json` and `fixtures/schedule_expected.json`. `cd backend; uv run python -m app.result_contract` prints the same check as a table.
