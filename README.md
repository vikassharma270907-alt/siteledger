# SiteLedger — Deterministic Construction Delivery, CSI Submittal & CPM Delay-Cascade Verification

**Kaya AI Hackathon — Track 02**  
**Schema Version:** `1.0` | **Posture:** Advisory Human-in-the-Loop (HITL) | **Synthetic Demo Dataset:** `indus_dc1` + `holdout_chiller_ch01`

SiteLedger is a deterministic construction gate-verification, CSI submittal compliance, and Critical Path Method (CPM) delay-cascade workbench. Multimodal extraction (offline RapidOCR / OpenCV QR / synchronized transcript JSON, plus optional gated `gemini-3.8-flash`) **only** extracts structured evidence candidates with source citations; **pure deterministic Python** computes every compliance verdict, calibrated confidence score, CPM forward/backward pass, Breaking-Point Risk Radar ranking, and recovery economics calculation.

---

## New: Catch-By Dates

Every incoming material gets a **catch-by date**: the last day a problem with it can be found and still be fixed without moving handover.

```text
catch_by_day = latest start of the first activity that needs the material - recorded fix time (days)
```

If the catch-by date falls before the material arrives, a gate check can still find the problem but cannot protect handover. The check then has to happen at the source: a vendor's pre-shipment nameplate photo or factory test record, checked with the same `verify_delivery_photo` pipeline. Results on the `indus_dc1` demo project, using fix times already defined in the fixtures ([backend/data/assumptions/catch_by.json](backend/data/assumptions/catch_by.json)) and the synthetic $180,000/day rate:

| Material | Arrives | Needed by (latest start) | Fix time | Catch-by | If found at the gate on arrival |
|---|---|---|---|---|---|
| `MAT-MVSWG` (Rev B vs Rev C) | Day 50 | A05, Day 62 | 14 d | Day 48 | `GATE_TOO_LATE`: handover Day 126, $360,000 |
| `MAT-BUSWAY` (short-ship) | Day 64 | A08, Day 68 | 6 d | Day 62 | `GATE_TOO_LATE`: handover Day 126, $360,000 |
| `MAT-GEN` (site-walk hold) | Day 55 | A06, Day 64 | 15 d | Day 49 | `GATE_TOO_LATE`: handover Day 130, $1,080,000 |
| `MAT-CDU` (flange rework) | Day 56 | A09, Day 78 | 12 d | Day 66 | `IN_TIME`: 10 days to spare, handover Day 124, $0 |

For 3 of the 4 materials with a recorded fix time, the receiving gate is already too late. Materials without a recorded fix time return `NO_FIX_DATA` with `needs_human=true` instead of a guessed date, and a catch-by date that has passed as of `as_of_day` returns `WINDOW_CLOSED`. The handover impact comes from a full CPM recompute. `backend/tests/test_catch_by.py` checks on 300 random schedules that finding a problem on the catch-by day keeps handover and finding it one day later moves handover by exactly one day.

- MCP: `plan_catch_by_dates(project_id="indus_dc1", as_of_day=None)` returns `CatchByPlanResponse`
- REST: `GET /api/catch-by?project_id=indus_dc1&as_of_day=40`
- Cost: deterministic local Python, no model call, $0.00 per run

---

## 1. 4-Layer Architecture

```text
┌──────────────────────────────────────────────────────────────────────────────┐
│ Layer 1: On-Device Privacy & Ingestion Guard (backend/app/privacy.py)        │
│ • OpenCV YuNet ONNX (face_detection_yunet_2023mar.onnx) local face blur      │
│ • Fail-closed privacy_blocked gate before any external VLM call              │
│ • HSV ShockWatch bright-red impact detection & OpenCV QR decoding            │
│ • PyMuPDF PDF quarantine: white-on-white, <3pt, low-alpha, injection regex   │
├──────────────────────────────────────────────────────────────────────────────┤
│ Layer 2: Gated Multimodal Extraction (backend/app/extractors.py)             │
│ • $0.00/run Offline Deterministic Mode: RapidOCR + QR + transcript JSON      │
│ • Optional Hybrid Mode: google-genai (gemini-3.8-flash) strict JSON schema   │
│ • Explicit, visible offline fallback on missing key, privacy block, or error │
├──────────────────────────────────────────────────────────────────────────────┤
│ Layer 3: Deterministic Verifier & CPM Engine (verifier.py, cpm_engine.py)    │
│ • Calibrated confidence: clip(w_tier * (0.4 + 0.6*a) * (0.5 + 0.5*c), 0,.99) │
│ • Mandatory human gate: confidence < 0.78, verdict != MATCH, or ShockWatch   │
│ • Kahn DAG validation, forward/backward CPM, recovery ROI, Risk Radar        │
├──────────────────────────────────────────────────────────────────────────────┤
│ Layer 4: Durable HITL Governance, MCP & Operator UI                          │
│ • LangGraph interrupt() + Command(resume=...) with SqliteSaver checkpoints   │
│ • SHA-256 hash-chained SQLite WAL audit log (UNIQUE idempotency_key)         │
│ • Server-derived approver identity (SITELEDGER_APPROVER_ID=SUPT-INDUS-01)    │
│ • Official MCP Python SDK v2.3.0 (MCPServer over stdio & /mcp StreamableHTTP)│
│ • FastAPI REST API + React 19 / Vite 8 / Tailwind v4 / Recharts cockpit      │
└──────────────────────────────────────────────────────────────────────────────┘
```

---

## 2. Exact Models & Package Versions

| Component | Exact Package / Artifact | Verified Version / Identifier |
|---|---|---|
| Multimodal VLM (optional Hybrid) | `google-genai` | `3.8.0` (`GEMINI_MODEL=gemini-3.8-flash`) |
| Face Detection Privacy Guard | `opencv-python-headless` + YuNet ONNX | `5.1.0.95` (`face_detection_yunet_2023mar.onnx`) |
| Local OCR | `rapidocr-onnxruntime` | `1.4.4` |
| PDF Inspection & Quarantine | `pymupdf` | `2.2` (`pymupdf>=1.27.0` dist) |
| Durable HITL Graph | `langgraph` + `langgraph-checkpoint-sqlite` | `1.2.25` / `3.1.3` |
| MCP Server & Client | `mcp[cli]` (`from mcp.server import MCPServer`) | `2.3.0` |
| Backend Web Framework | `fastapi` + `pydantic` | `0.165.2` / `pydantic>=2.9.0` |
| Frontend Operator Cockpit | `react` / `vite` / `tailwindcss` / `recharts` / `oxlint` | `19.3.1` / `8.4.0` / `4.3.5` / `3.11.3` / `1.94.0` |

---

## 3. Quickstart (1-Command Setup & Run)

### Prerequisites
- Python `>=3.12` and [`uv`](https://docs.astral.sh/uv/)
- Node.js `>=20` and `npm`

### Backend (`uv`)
Run the FastAPI server (REST API at `http://localhost:8000` + mounted MCP Streamable HTTP at `http://localhost:8000/mcp`):

```bash
cd backend && uv sync && uv run uvicorn app.main:app --reload --port 8000
```

### Frontend (`npm`)
Run the Vite operator cockpit at `http://localhost:5173`:

```bash
cd frontend && npm install && npm run dev
```

*(Optional)* Configure `VITE_API_BASE_URL` if pointing the frontend at a non-local backend URL (defaults to `http://localhost:8000`), and `GEMINI_API_KEY` + `GEMINI_MODEL=gemini-3.8-flash` on the backend only when testing optional Hybrid mode.

---

## 4. Official MCP Python SDK v2.3+ Integration

SiteLedger exposes 6 typed tools (`outputSchema` generated automatically from Pydantic v2 models) via `MCPServer("SiteLedger")` in [backend/app/mcp_server.py](backend/app/mcp_server.py):

- `verify_delivery_photo(artifact_id, receiving_bay="Bay A", mode="offline", project_id="indus_dc1")`
- `extract_sitewalk_decisions(artifact_id, zone_id="Zone-GenYard", synthetic_speaker_role="ROLE-SUPT-01", mode="offline", project_id="indus_dc1")`
- `simulate_delay_cascade(material_id, extra_delay_days, daily_delay_cost_usd=180000.0, project_id="indus_dc1")`
- `get_risk_radar(project_id="indus_dc1", top_k=8)`
- `approve_escalation_action(thread_id, decision, notes="")`

### Stdio Transport & MCP Inspector
```bash
# From repo root:
uv run --directory backend mcp dev app/mcp_server.py
# Or inside backend/:
cd backend && uv run mcp dev app/mcp_server.py
```

### Streamable HTTP Transport (`/mcp`)
Mounted onto FastAPI at `/mcp` via `mcp.streamable_http_app(streamable_http_path="/")`, entering `async with mcp.session_manager.run():` inside FastAPI `lifespan` and exposing `Mcp-Session-Id` via `CORSMiddleware`.

### Standalone Amber MCP Stand-In Demo
Runs an end-to-end MCP client session (`async with Client(mcp) as client:`) in an isolated temporary SQLite directory:

```bash
cd backend && uv run python scripts/demo_amber_mcp.py
```

---

## 5. Measured Benchmark Results

Measured verbatim by running `cd backend && uv run python scripts/benchmark.py` using an isolated temporary SQLite DB (`SITELEDGER_DB_PATH` & `SITELEDGER_CHECKPOINT_DB` in `tempfile.TemporaryDirectory`) with 5 real timed iterations per offline case:

### Offline Deterministic Mode (`mode="offline"`, `$0.000000/run`)

| Case | Kind | Mean (ms) | p50 (ms) | p95 (ms) | Cost/Run ($) | Observed Result |
|---|---|---:|---:|---:|---:|---|
| `FIX-02` | `gate_photo` | `12508.96` | `12789.52` | `20912.81` | `0.000000` | `HOLD (conf=0.799)` |
| `FIX-03` | `gate_photo` | `7485.17` | `6411.69` | `9944.46` | `0.000000` | `HOLD (conf=0.799)` |
| `FIX-04` | `gate_photo` | `10471.53` | `7686.36` | `16666.04` | `0.000000` | `REVIEW (conf=0.570)` |
| `FIX-10` | `gate_photo` | `8238.56` | `6774.76` | `12460.93` | `0.000000` | `HOLD (conf=0.799)` |
| `FIX-09` | `sitewalk_audio` | `1289.78` | `1088.22` | `1716.63` | `0.000000` | `REVIEW (conf=0.840, decisions=1)` |
| `MAT-MVSWG (+14d)` | `cpm_cascade` | `10.85` | `10.77` | `11.73` | `0.000000` | `handover=126d (net_savings=$324,000)` |
| **ALL OFFLINE (`n=30`)** | **Aggregate** | **`6667.47`** | **`6469.64`** | **`16242.91`** | **`0.000000`** | **30/30 deterministic** |

### Hybrid Mode (`FIX-02`, `gemini-3.8-flash`, `n=2`)

| Metric / Run | Observed Value |
|---|---|
| Mean / p50 / p95 Latency | `5759.73 ms` / `5759.73 ms` / `6642.98 ms` |
| Cost per Run | `$0.000000` |
| Run 1 | `status="offline_fallback"`, `verdict="HOLD"`, `confidence=0.799`, `mode_used="offline_fallback"`, `latency_ms=6741.12`, `estimated_cost_usd=0.0` |
| Run 2 | `status="offline_fallback"`, `verdict="HOLD"`, `confidence=0.799`, `mode_used="offline_fallback"`, `latency_ms=4778.33`, `estimated_cost_usd=0.0` |

*Note on Hybrid Mode observation:* In the benchmark environment, `GEMINI_API_KEY` was present, YuNet blurred 1 synthetic face (`privacy_blocked=False`), and `google-genai` invoked `gemini-3.8-flash`, which returned `401 UNAUTHENTICATED` for the configured credential—triggering SiteLedger's visible `offline_fallback` to local RapidOCR at `$0.000000/run`. Photo and audio results now also carry `fallback_reason` (for example `Gemini API error 401 UNAUTHENTICATED: API key not valid…`, with any key redacted), and the Gate and Site-Walk panels show it, so an offline result is never mistaken for a model result. A Google AI Studio API key is required for hybrid mode; no live Gemini call has succeeded in this repository's measurements, so no hybrid accuracy or latency is claimed.

### Where offline photo time goes

Per-stage timings on the development machine (CPU, warm engines, 960×640 synthetic labels): RapidOCR detection and recognition 0.4–2.3 s per label, YuNet face detection 125–205 ms, local QR decode 93–130 ms, ShockWatch HSV check 14–32 ms. OCR dominates. Disabling RapidOCR's text-angle classifier produced identical text on all nine photo fixtures and cut total OCR time from 16.8 s to 13.7 s (about 18%); it is not enabled because rotated field labels would need it.

### Offline verdicts and confidence

All nine photo fixtures return their catalogued verdict in offline mode. The measured confidence per fixture, with the `w_tier` / `a_cross` / `c_fields` inputs, is tabulated in [CONTRACTS.md §4](CONTRACTS.md) and pinned by `backend/tests/test_verifier_cases.py`.

---

## 6. Privacy Guarantees & Safety Controls

- **Synthetic & Equipment-Only Data:** All images, audio clips (`sitewalk_gen04.wav`), CSI PDFs, and schedules are 100% synthetic (`synthetic: true`). Actors use anonymized role/device IDs only (`ROLE-SUPT-01`, `DEV-GATE-02`, `SUPT-INDUS-01`).
- **On-Device Face Redaction Gate:** `cv2.FaceDetectorYN` (`face_detection_yunet_2023mar.onnx`) executes locally before any external network call, applies Gaussian blur to detected face regions, and sets `privacy_blocked=True` (blocking outbound VLM uploads) on unreadable images, missing models, or ambiguous detections.
- **PDF Prompt-Injection Quarantine:** PyMuPDF inspects every text span in uploaded/registered submittals and quarantines white-on-white (`>= #F5F5F5`), micro-font (`< 3.0pt`), low-alpha (`<= 15`), and instruction-override regex matches (`SPEC-POISON`).
- **Opaque Artifact IDs:** MCP tools and `/api/media/{media_id}` only resolve registered opaque IDs (`FIX-01`, `UPL-*`, `RED-*`), rejecting raw filesystem paths, path traversals, and arbitrary URLs.
- **Server-Derived Approver Identity & Hash-Chained Audit:** `approver_id` is resolved strictly from server config (`SITELEDGER_APPROVER_ID`), never model input. Every decision downstream of LangGraph `interrupt()` commits once per `idempotency_key` in a SHA-256 hash-chained SQLite WAL ledger.

---

## 7. Documented Limitations

- **Advisory Posture Only:** All NCR (`NCR_ISSUED`) and RFI (`RFI_DRAFTED`) outputs are local simulated drafts. SiteLedger does not send emails, modify ERP/Procore records, mutate the baseline schedule, or connect to Kaya AI's private Amber instance.
- **CPU OCR Latency:** Offline photo verification runs YuNet + RapidOCR locally on CPU (~6.2–12.5s average per gate image on CPU, including first-run model warmup), whereas deterministic CPM cascade simulation completes in ~10.85 ms.
- **Hybrid VLM Credential Requirement:** Hybrid mode requires a valid `GEMINI_API_KEY` with access to `GEMINI_MODEL` (`gemini-3.8-flash`); otherwise, calls visibly degrade to `offline_fallback` (`$0.000000/run`).
- **Ephemeral Cloud Storage on Free Tier:** The included `render.yaml` stores SQLite and LangGraph checkpoint databases in `/tmp/` on Render's free tier, so audit/approval state resets across container restarts and fixture media auto-re-seeds on startup.

---

## 8. Verification & Test Commands

```bash
# 1. Backend pytest suite (FastAPI, MCP Client E2E, LangGraph durable approvals, CPM, privacy,
#    hybrid fallback visibility, media isolation, Stage-0 Result contract)
cd backend && uv run pytest -v

# 2. Stdlib-only baseline schedule, 6 scenarios, and 8 material breakpoints check
python verify_fixtures.py

# 3. Stage-0 Result contract: F01–F08 and six scenarios validated against contracts/result.schema.json
cd backend && uv run python -m app.result_contract

# 4. Frontend lint, unit tests (Vitest + Testing Library), TypeScript + Vite production build
cd frontend && npm run lint && npm test && npm run build

# 5. Live browser E2E (Playwright): starts uvicorn on :8000 and vite preview on :4173 with an
#    isolated temp database and media directory, offline mode only
cd frontend && npx playwright install chromium && npm run test:e2e

# 6. Standalone Amber MCP Client demo
cd backend && uv run python scripts/demo_amber_mcp.py

# 7. Reproducible latency & cost benchmark
cd backend && uv run python scripts/benchmark.py
```

GitHub Actions (`.github/workflows/ci.yml`) runs checks 1–4 on every push and pull request, then fails the backend job if the tests wrote any file into `backend/data/uploads` or `backend/data/redacted`. Codex PR review (`.github/workflows/codex-review.yml`) runs separately.

### Runtime paths

| Variable | Default | Purpose |
|---|---|---|
| `SITELEDGER_DB_PATH` | `backend/data/siteledger.db` | Audit ledger, approvals and media registry |
| `SITELEDGER_CHECKPOINT_DB` | `backend/data/langgraph_checkpoints.db` | LangGraph `SqliteSaver` checkpoints |
| `SITELEDGER_TEMP_DIR` | unset | When set, uploads go to `<dir>/uploads` and redacted images to `<dir>/redacted` |
| `SITELEDGER_UPLOADS_DIR`, `SITELEDGER_REDACTED_DIR` | unset | Explicit overrides that take precedence over `SITELEDGER_TEMP_DIR` |
| `SITELEDGER_APPROVER_ID` | `SUPT-INDUS-01` | Server-side approver identity |

The test suite, the benchmark, the Amber demo and the Playwright run all point these at temporary directories, so none of them write into `backend/data/`.

### Stage-0 Result contract

`backend/app/result_contract.py` emits Draft 2020-12 `Result` envelopes for the `DEMO-DC7` dataset in `fixtures/`: exact PO-line receiving rules for cases F01–F08 and the six dated scenarios with integer-cent economics, all computed by the same CPM solver. It is a conformance surface for the published contract, separate from the operational `indus_dc1` API; see [CONTRACTS.md §5](CONTRACTS.md).

---

## 9. Deployment Configs

- **Backend (Render Free Tier):** [render.yaml](render.yaml) (`rootDir: backend`, `healthCheckPath: /api/health`, `/tmp/siteledger.db` & `/tmp/langgraph_checkpoints.db`).
- **Frontend (Vercel Vite SPA):** [frontend/vercel.json](frontend/vercel.json) (`outputDirectory: dist`, SPA rewrite to `/index.html`).
