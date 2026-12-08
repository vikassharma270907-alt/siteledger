# SiteLedger — Full-Power AI Agent Handoff (`2026-12-08`)

> **Purpose:** Complete, verified project transfer guide for an incoming AI engineering agent (or multi-agent Swarm coordinator) to take over **SiteLedger** at `d:\kaya ai hackathon` and continue building, hardening, and shipping at maximum capability.

---

## 1. Project Identity & Current Snapshot

- **Project Name:** SiteLedger (Kaya Track 02 — Deterministic Construction Delivery, CSI Submittal Compliance & CPM Delay-Cascade Verification Workspace).
- **Posture:** Advisory, human-in-the-loop (`schema_version: "1.0"`, `synthetic: true`). Drafts local NCR/RFI records strictly downstream of LangGraph `interrupt()`; never sends external emails, mutates the baseline schedule, or claims live connectivity to Kaya AI's private Amber instance.
- **Git State (`git log -n 1`):**
  - Only 1 commit exists: `3876737 stage0: lock models, contracts, data, and monorepo bootstrap`.
  - **All Stage 1–3 application code is currently uncommitted in the working tree**:
    - Modified: `.vscode/settings.json`, `backend/.vscode/settings.json`, `backend/scripts/setup-project.ps1`, `frontend/scripts/setup-project.ps1`, `scripts/setup-project.ps1`, `frontend/src/App.tsx`.
    - Untracked: `AGENTS.md`, `.github/workflows/codex-review.yml`, `backend/app/{audit_db,cpm_engine,data_loader,extractors,main,mcp_server,privacy,verifier,workflow}.py`, `backend/scripts/generate_fixtures.py`, `backend/data/fixtures/`, `backend/data/redacted/`, `backend/data/uploads/`, `backend/tests/*.py`, `frontend/src/api.ts`, `frontend/src/components/*.tsx`.

### Verified Baseline Checks (Observed Directly on `2026-12-08`)

| Check | Command | Result |
|---|---|---|
| Schedule & fixture math | `python verify_fixtures.py` | **PASS** (exit `0`: verified baseline Day `124`, `6` scenarios, `8` material breakpoints) |
| Backend test suite | `cd backend; uv run pytest -v` | **PASS** (`47 passed in 177.37s` across 5 test files) |
| Frontend lint | `cd frontend; npm run lint` | **PASS** (`oxlint`: `0` warnings, `0` errors across `11` files) |
| Frontend typecheck & build | `cd frontend; npm run build` | **PASS** (`tsc -b && vite build`, `4.80s`; Vite warns `dist/assets/index-Bb4Jm5Ig.js` is `749.84 kB` > `500 kB`) |

---

## 2. Authoritative Context Pointers (Read First)

Do not guess rules or API contracts—read these canonical files directly when a branch applies:

| File | When to Read | What It Governs |
|---|---|---|
| `.agent/rules/siteledger.md` | Always first | 6 non-negotiable invariants (AI extraction-only boundary, MCP v2.3+ rules, GenAI SDK & `$0.00/run` offline mode, LangGraph `interrupt()` + SQLite WAL SHA-256 chain, YuNet privacy & anti-fabrication, Swarm worker discipline) |
| `CONTRACTS.md` | Before touching API/MCP/confidence | Exact REST endpoints (`http://localhost:8000`), 5 MCP tools, confidence formula & thresholds (`0.78`, `FIX-04`, `FIX-05`, `FIX-06`, `FIX-10`) |
| `AGENTS.md` | Before coding or reviewing | Repo layout, dual Codex + CodeRabbit review workflow, full code-review checklist |
| `contracts/result.schema.json` & `contracts/README.md` | When aligning/exporting `Result` schema | JSON Schema Draft 2020-12 (`DEMO-DC7` / `Result` shape) and runtime referential rules |
| `fixtures/README.md` | When touching root `fixtures/` | Stage-0 `DEMO-DC7` / `F01..F08` dataset & `verify_fixtures.py` rules |

---

## 3. Implemented Architecture Map

### 3.1 Backend (`backend/`, Python `>=3.12`, managed by `uv`)
Key dependencies (`backend/pyproject.toml`): `fastapi>=0.165.0`, `langgraph>=1.2.25`, `langgraph-checkpoint-sqlite>=3.1.3`, `mcp[cli]>=2.3.0`, `google-genai>=3.8.0`, `opencv-python-headless>=5.1.0.95`, `pymupdf>=1.27.0`, `rapidocr-onnxruntime>=1.4.4`, `reportlab>=5.1.3`, `pydantic>=2.9.0`, `pytest>=9.2.0`.

- `backend/app/models.py`: Strict Pydantic v2 schemas (`DeliveryVerificationResult`, `CascadeResult`, `SiteWalkResult`, `RiskRadarResponse`, `ApprovalResult`, `PendingApprovalItem`, `AuditTrailResponse`, `PdfInspectResult`, `FixtureSummary`, `ExtractedLabelEvidence`, `ExtractedAudioEvidence`).
- `backend/app/data_loader.py`: Opaque ID regex validator (`_validate_opaque_id`), Kahn's topological DAG validator (`validate_project_dag`), project loader (`indus_dc1`, `holdout_chiller_ch01`), `fixture_catalog.json` resolver.
- `backend/app/cpm_engine.py`: Deterministic forward/backward CPM solver (`solve_cpm`), `build_baseline_bars`, `simulate_cascade` + bounded expedite recovery optimizer (`_compute_recovery_options`), `compute_risk_radar` (1..365-day binary search for breaking points, `RiskScore = (1 - confidence) * (100 / bp)`, `silent_killer_flag = risk_score > 4.0`).
- `backend/app/privacy.py`: Local OpenCV `cv2.FaceDetectorYN` using `backend/models/face_detection_yunet_2023mar.onnx` (`redact_faces_local`, blurs detected faces and fails closed with `privacy_blocked=True` on scores `[0.35, 0.70)` or unreadable/unmaskable regions), `is_safe_for_external_vlm`, HSV red `detect_shockwatch_red`, `decode_qr_local` (never follows URLs), `inspect_pdf_with_quarantine` (PyMuPDF white-on-white / low-alpha, `<3pt`, regex prompt injections).
- `backend/app/extractors.py`: `extract_label_offline` (local QR + RapidOCR, preserves conflicting `qty_readings`), `extract_label_gemini` (`from google import genai` / `types`, `GEMINI_MODEL` defaulting to `gemini-3.8-flash`, blocked when `privacy_blocked=True` or `GEMINI_API_KEY` unset, visible `offline_fallback` on errors), `extract_sitewalk_audio` (Gemini audio or synchronized offline transcript JSON).
- `backend/app/verifier.py`: `compute_calibrated_confidence` (`clip(w_tier * (0.4 + 0.6*a_cross) * (0.5 + 0.5*c_fields), 0.0, 0.99)`), `verify_delivery_against_project`, `verify_sitewalk_decisions`. Enforces `needs_human=True` whenever `confidence < 0.78`, `verdict != "MATCH"`, or `shockwatch_triggered=True`.
- `backend/app/audit_db.py`: SQLite WAL persistence (`backend/data/siteledger.db` or `SITELEDGER_DB_PATH`), `media_registry`, `pending_approvals`, `verification_results`, and `audit_log` with SHA-256 hash chaining (`GENESIS` -> `prev_hash|idempotency_key|payload_hash`) plus `UNIQUE(idempotency_key)` + `INSERT OR IGNORE` + payload mismatch rejection.
- `backend/app/workflow.py`: LangGraph `StateGraph` (`_human_gate_node` calling `interrupt()` -> `_commit_audit_node` via `Command(resume=...)`) backed by `SqliteSaver` (`backend/data/langgraph_checkpoints.db` or `SITELEDGER_CHECKPOINT_DB`). Resolves `approver_id` strictly server-side from `SITELEDGER_APPROVER_ID` (default `"SUPT-INDUS-01"`).
- `backend/app/mcp_server.py`: Official MCP v2.3+ `MCPServer("SiteLedger")` (never `FastMCP`) exposing 5 tools (`verify_delivery_photo`, `extract_sitewalk_decisions`, `simulate_delay_cascade`, `get_risk_radar`, `approve_escalation_action`), `streamable_http_app(streamable_http_path="/")` with `TransportSecuritySettings` DNS rebinding protection, and `stdio` via `mcp.run()`.
- `backend/app/main.py`: FastAPI REST server mounting `/mcp` inside `lifespan` (`async with mcp.session_manager.run():`) and exposing `Mcp-Session-Id` via `CORSMiddleware`.
- `backend/scripts/generate_fixtures.py`: Deterministic synthetic fixture generator for `FIX-01..FIX-10`, `SPEC-POISON`, 9 CSI submittal PDFs, and `sitewalk_gen04.wav` + transcript JSON.
- `backend/tests/`: 5 suites (`test_cpm_and_radar.py`, `test_fixtures_and_privacy.py`, `test_langgraph_audit.py`, `test_mcp_e2e.py`, `test_verifier_cases.py`) totaling 47 passing tests.

### 3.2 Frontend (`frontend/`, React 19 + Vite 8 + TypeScript 7 + Tailwind CSS v4)
- `frontend/src/api.ts`: Typed REST client against `import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000'`.
- `frontend/src/App.tsx`: Command header (mode switcher `Offline ($0)` / `Online Hybrid`, `PDF Security Guard` modal trigger, `Sync` button), 8 1-click demo scenario buttons (`S1`–`S4`, `ShockWatch Red`, `Conflicting Qty`, `Unknown Vendor`, `Holdout CH-01`), and 6 workspace tabs:
  1. `GateVerifier.tsx` — fixture selector, drag/drop upload, receiving bay selector, field diff table, bbox/quote citations, redacted image preview, cascade preview.
  2. `AudioWalkVerifier.tsx` — site-walk audio fixture/upload, zone/speaker role inputs, timestamped quotes, cascade preview.
  3. `CascadeGantt.tsx` — deterministic simulation controls, baseline vs slipped CPM Gantt bars, critical path & recovery economics.
  4. `RiskRadarPanel.tsx` — Recharts bar chart + breaking-point / Silent Killer table (`risk_score > 4.0`).
  5. `ApprovalInbox.tsx` — LangGraph pending/decided items with `approve` / `edit` / `reject` actions.
  6. `AuditTrailTable.tsx` — SHA-256 hash-chained ledger, `chain_verified` indicator, CSV export.
  7. `PdfGuardModal.tsx` — PyMuPDF inspection & hidden prompt-injection quarantine view.

---

## 4. Known Gaps, Tech Debt & Immediate Backlog

These concrete issues were observed directly in the repository and are ideal high-impact targets for the incoming full-power build:

1. **Test Media Leakage & `.gitignore` Hygiene (`P1`)**
   - `backend/tests/conftest.py` sets `SITELEDGER_TEMP_DIR`, yet `backend/app/privacy.py` (`DEFAULT_REDACTED_DIR = backend/data/redacted`) and `backend/app/workflow.py` (`UPLOADS_DIR = backend/data/uploads`) ignore `SITELEDGER_TEMP_DIR`. Every test run writes `UPL-*` and `*_redacted.png` files into `backend/data/uploads/` and `backend/data/redacted/`.
   - `backend/.gitignore` only ignores `__pycache__/` and `.venv`; `data/uploads/`, `data/redacted/`, and `data/*.db*` are not ignored there.
   - **Action:** Wire `SITELEDGER_TEMP_DIR` (or explicit `SITELEDGER_UPLOADS_DIR` / `SITELEDGER_REDACTED_DIR`) in `privacy.py` and `workflow.py`, clean stale test-generated files in `backend/data/uploads/` and `backend/data/redacted/`, and update `.gitignore` before committing Stage 1–3.

2. **Broken/Template GitHub CI Workflow (`.github/workflows/ci.yml`) (`P1`)**
   - `.github/workflows/ci.yml` still contains a generic template checking `campushire-relay`, `switch_agent`, and `run_all_tests.py` instead of SiteLedger's actual checks (`python verify_fixtures.py`, `cd backend && uv run pytest -v`, `cd frontend && npm run lint && npm run build`).
   - Note: Also check duplicate `.github/`, `.coderabbit.yaml`, `.mcp.json`, `.vscode/`, and `scripts/` inside `backend/` and `frontend/` created by running `setup-project.ps1` in subpackages.

3. **Frontend Bundle Splitting, Unused Template Assets & UI E2E Tests (`P2`)**
   - `npm run build` warns that `dist/assets/index-Bb4Jm5Ig.js` is `749.84 kB` (> `500 kB`). Lazy-load heavy tabs (e.g., `RiskRadarPanel` with `recharts`) via `React.lazy` + `Suspense` or configure Vite/Rolldown `manualChunks` (`frontend/vite.config.ts`).
   - Template leftovers still present: `frontend/src/App.css`, `frontend/src/assets/{hero.png,react.svg,vite.svg}`, and `backend/src/backend/__init__.py`. Verify nothing references them before removing.
   - Frontend currently has `oxlint` + `tsc -b` + `vite build`, but **no frontend unit/component tests and no live browser E2E suite** against a running FastAPI server (`uvicorn app.main:app` + Vite dev/preview via Playwright or Chrome DevTools MCP).

4. **Dual Fixture/Schema Relationship (`contracts/result.schema.json` vs `backend/app/models.py`) (`P2`)**
   - Root `contracts/result.schema.json` + `fixtures/{project.json, delivery_cases.json, schedule_expected.json}` model `DEMO-DC7` (`F01..F08`, integer cents, `sources` with JSON Pointer / `bbox_px`).
   - `backend/data/{indus_dc1.json, holdout_chiller_ch01.json}` + `backend/app/models.py` implement the operational `DeliveryVerificationResult` / `CascadeResult` / `SiteWalkResult` / `RiskRadarResponse` API & MCP contracts.
   - **Action:** Decide whether to add an explicit Draft 2020-12 `Result` serializer/endpoint/test validating against `contracts/result.schema.json` (and/or test `fixtures/delivery_cases.json` `F01..F08`), or document the relationship clearly in root `README.md`.

5. **Live Hybrid Mode Verification & Root Documentation (`P2`)**
   - No `.env` exists locally (`GEMINI_API_KEY` unset); offline `$0.00/run` mode and mocked Gemini fallback pass, while live `GEMINI_API_KEY` multimodal extraction (`gemini-3.8-flash`) has not been smoke-tested against the live API yet.
   - No root `README.md` or single-command local dev launcher (`start` backend + frontend) exists yet.

6. **Git Commit Discipline (`P1`)**
   - Commit the verified Stage 1–3 codebase cleanly after cleaning test artifact leaks and aligning `.gitignore`, while keeping `.coderabbit.yaml` and `.github/workflows/codex-review.yml` intact.

---

## 5. Full-Power Execution Protocol for the Incoming Agent

Operate at **maximum capability** while strictly obeying `.agent/rules/siteledger.md` and `AGENTS.md`:

### 5.1 Multi-Agent / Swarm Orchestration (when supported by host)
- **Role & Sizing:** Act as **Coordinator** (`swarm{action: "title", ...}` or equivalent parallel agent runner). Never run large multi-file engineering sequentially if parallel workers can own disjoint files/modules.
- **Models & Reasoning:** Pin frontier thinking models (`claude-opus-4-6-thinking` default, fallback `claude-sonnet-4-6` / `gemini-3.8-flash-high`), `effortLevel: "max"`, `reasoningEffort: "high"`, `maxThinkingTokens: 65536`, `useAiCredits: true`.
- **Workspace Isolation:**
  - Authoring workers: `workspace: "share"` (or `"branch"`) with strict non-overlapping file ownership.
  - Verifier workers (`1` per `2–4` authors): `workspace: "inherit"` — read diffs, run `python verify_fixtures.py`, `uv run pytest`, `npm run lint`, `npm run build`, and live browser checks; report failures by `#seq`.
  - Keep `.vscode/settings.json` max-effort & telemetry opt-out flags (`CLI_HUB_NO_ANALYTICS=1`, `ARCHIFY_UPDATE_CHECK_DISABLED=1`, `DO_NOT_TRACK=1`) intact.

### 5.2 Requirement-Driven Suite & Skill Routing
Match tools to the task rather than guessing:
- **Repo Navigation & Diagrams:** `graphify` (`graphify-mcp`), `understand-anything`, `archify` / `archify-pr`.
- **Planning & Engineering Discipline:** `obra-superpowers` (`brainstorming`, `writing-plans`, `subagent-driven-development`, `test-driven-development`, `systematic-debugging`, `verification-before-completion`), `mattpocock-skills` (`tdd`, `diagnosing-bugs`, `grilling`), `gsd` / `ralph`, `context-mode` (`ctx_execute` / `ctx_search` for large logs).
- **Live Library Docs:** `context7` (`resolve-library-id`, `query-docs`) for FastAPI, LangGraph v1.2+, MCP Python SDK v2.3+, `google-genai`, React 19, Tailwind CSS v4, Recharts.
- **UI Craft & Live Browser QA:** `vercel-react-architect`, `web-design-auditor`, `ui-ux-architect`, `impeccable`, `unslop`, `taste-designer` + live verification via `chrome-devtools` MCP or Playwright (zero hardcoded timers/metrics, dark industrial precision aesthetic).
- **Dual Review & Security Gates:** Run BOTH `codex-review` (`codex_review_status`, `codex_review_changes`, `codex_review_diff`) and `coderabbit` (`code-reviewer`) rules; run `skillspector` (`--no-llm`), `scrutineer`, `trivy`, `trufflehog`, and localhost-only `strix` / `nuclei` before shipping.

---

## 6. Local Dev & Verification Runbook

```powershell
# 1. Verify root Stage-0 CPM baseline, 6 scenarios, and 8 material breakpoints
python verify_fixtures.py

# 2. Regenerate synthetic fixtures if needed
cd backend; uv run python scripts/generate_fixtures.py

# 3. Run full backend test suite (47 tests, isolated offline $0.00/run mode)
cd backend; uv run pytest -v

# 4. Run FastAPI + Streamable HTTP MCP server (port 8000)
cd backend; uv run uvicorn app.main:app --reload --port 8000

# 5. Run MCP server over stdio (separate process)
cd backend; uv run python -m app.mcp_server

# 6. Lint, typecheck, and build frontend
cd frontend; npm run lint; npm run build

# 7. Run Vite frontend dev server (port 5173)
cd frontend; npm run dev
```

### Mandatory Pre-Completion Gate
Before declaring any work complete, verify all four pass cleanly after your final edit:
1. `python verify_fixtures.py`
2. `cd backend; uv run pytest -v` (zero skipped or weakened assertions)
3. `cd frontend; npm run lint; npm run build`
4. Live end-to-end smoke check (API + `/mcp` + UI tabs + zero console/network errors) when runtime/UI code changed.
