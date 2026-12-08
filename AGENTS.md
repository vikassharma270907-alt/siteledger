# SiteLedger — Agent & Code Review Guide

SiteLedger is a deterministic construction delivery, CSI submittal compliance, and CPM delay-cascade verification workspace built with an advisory human-in-the-loop approval architecture.

## Repository Layout

- `backend/` — Python `>=3.12` (`backend/pyproject.toml`): FastAPI (`backend/app/main.py`), LangGraph + SQLite checkpointing (`backend/app/workflow.py`, `backend/app/audit_db.py`), official MCP Python SDK v2.3+ (`backend/app/mcp_server.py`), OpenCV YuNet face detection & PyMuPDF PDF quarantine (`backend/app/privacy.py`), RapidOCR + gated Google GenAI extractor (`backend/app/extractors.py`), deterministic CPM & Risk Radar (`backend/app/cpm_engine.py`, `backend/app/verifier.py`), and `pytest` suite (`backend/tests/`).
- `frontend/` — React 19 + Vite + TypeScript + Tailwind CSS v4 (`frontend/package.json`), linted with `oxlint` (`npm run lint`) and typechecked/built via `tsc -b && vite build` (`npm run build`).
- `contracts/` — JSON Schema Draft 2020-12 (`contracts/result.schema.json`), example payload (`contracts/example_verify_delivery.json`), and contract notes (`contracts/README.md`).
- `fixtures/` — Synthetic project snapshot (`fixtures/project.json`), delivery cases (`fixtures/delivery_cases.json`), schedule expectations (`fixtures/schedule_expected.json`), and raster label PNGs (`f01-clean.png`..`f04-conflicting-qty.png`).
- `verify_fixtures.py` — Stdlib-only recomputation check for baseline schedule, 6 scenarios, and 8 material breakpoints (`python verify_fixtures.py`).
- `CONTRACTS.md` & `.agent/rules/siteledger.md` — Canonical API/MCP contracts and non-negotiable engineering invariants.

## Dual Code Review Workflow

Automated **Codex PR Code Review** (`.github/workflows/codex-review.yml`) and local Antigravity `codex-review` MCP tools run **alongside** **CodeRabbit** (`.coderabbit.yaml`) and CI (`.github/workflows/ci.yml`). Keep `.coderabbit.yaml` and `.github/workflows/ci.yml` intact; Codex complements rather than replaces CodeRabbit.

## Mandatory Code Review Checklist

Ground every review against `.agent/rules/siteledger.md` and `CONTRACTS.md`:

1. **Deterministic Core vs. AI Extraction**
   - Multimodal AI models ONLY extract and cite unstructured evidence into strict JSON candidates.
   - Pure deterministic Python MUST compute all PO/CSI verdicts, confidence scores (`clip(w_tier * (0.4 + 0.6 * a_cross) * (0.5 + 0.5 * c_fields), 0.0, 0.99)`), CPM passes, Breaking-Point Risk Radar, and recovery economics.
2. **Official MCP Python SDK v2.3+ (`mcp[cli]>=2.3.0`)**
   - MUST import `from mcp.server import MCPServer` (NEVER `FastMCP`).
   - Pass transport options ONLY to `mcp.run()` or `mcp.streamable_http_app(streamable_http_path="/")`, never to `MCPServer(...)`.
   - FastAPI `/mcp` mount MUST enter `async with mcp.session_manager.run():` in `lifespan` and expose `Mcp-Session-Id` in `CORSMiddleware`.
   - Tools accept opaque `artifact_id` / `fixture_id` strings registered locally (never arbitrary URLs or raw filesystem paths) and must never claim live connectivity to Kaya AI's private Amber instance.
3. **Google GenAI SDK & `$0.00/run` Offline Mode**
   - MUST use `from google import genai` and `from google.genai import types` (never deprecated `google-generativeai`).
   - Read model from `GEMINI_MODEL`, defaulting to `gemini-3.8-flash` (or `gemini-3.5-flash-lite`; never deprecated `gemini-2.5-flash`, `3.5-flash`, or `3.7-flash`).
   - Must execute cleanly in `$0.00/run` offline deterministic mode when `mode="offline"` or `GEMINI_API_KEY` is unset; keep fallbacks explicit and never silently return mocked results.
4. **LangGraph Durable Approvals & Hash-Chained SQLite Audit**
   - Maintain advisory posture: NCR/RFI records are local simulated drafts; never send external emails, mutate the baseline schedule, or auto-publish.
   - Commit side effects strictly downstream of LangGraph `interrupt()` and resume via `Command(resume=...)`.
   - Persist committed actions in the SHA-256 hash-chained SQLite WAL audit table using `UNIQUE(idempotency_key)` + `INSERT OR IGNORE`, rejecting payload mismatches on duplicate keys.
   - Derive `approver_id` strictly server-side from local session/config (`SITELEDGER_APPROVER_ID`, default `"SUPT-INDUS-01"`), never from model arguments.
5. **Privacy, PDF Quarantine & Anti-Fabrication**
   - Equipment-only photos, synthetic fixtures/voices, and anonymized role/device IDs only (`ROLE-SUPT-01`, `DEV-GATE-02`); zero real people recorded, tracked, or identified.
   - OpenCV `cv2.FaceDetectorYN` (YuNet) MUST run locally before any external API call: Gaussian-blur detected faces and enforce `privacy_blocked=True` to block external VLM calls on unredacted/ambiguous person regions.
   - PyMuPDF PDF inspection must quarantine white-on-white text, `<3pt` hidden text, low-alpha text, and prompt-injection strings.
   - Enforce human gates whenever `confidence < 0.78`, `verdict != "MATCH"`, or `shockwatch_triggered = True` (unknown tags emit `UNMATCHED` with `needs_human=True`; ShockWatch red forces `HOLD`/`REVIEW`). Never invent POs, vendors, model numbers, ETAs, citations, benchmarks, or hardcoded UI metrics/timers.
6. **Tests & Verification**
   - Never delete or weaken test assertions to make checks pass.
   - Run `python verify_fixtures.py`, backend `pytest` (`cd backend && uv run pytest`), and frontend checks (`cd frontend && npm run lint && npm run build`) when touching respective components.
