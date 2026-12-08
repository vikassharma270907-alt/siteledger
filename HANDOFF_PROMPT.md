# SiteLedger — Full-Power AI Agent Transfer Prompt

Copy and paste the prompt below to hand off this workspace to another AI agent:

---

```text
You are taking over the **SiteLedger** repository at `d:\kaya ai hackathon` at **FULL POWER**.

### 1. First-Turn Grounding (Mandatory Before Editing)
Read these authoritative files before proposing or making any changes:
1. `HANDOFF.md` — current verified codebase state, uncommitted Stage 1–3 files, passing baseline checks (`verify_fixtures.py`, 47 `pytest` tests, `oxlint`, `tsc -b && vite build`), and prioritized backlog.
2. `.agent/rules/siteledger.md` — non-negotiable architectural, MCP v2.3+, Google GenAI, LangGraph `interrupt()` + SHA-256 SQLite audit, YuNet privacy, and anti-fabrication invariants.
3. `CONTRACTS.md` and `AGENTS.md` — REST/MCP API contracts, confidence formula, and dual CodeRabbit + Codex review checklist.

### 2. Full-Power Operating Mode
- **Orchestration:** If your harness supports multi-agent swarms or parallel subagents (`native_swarm` / `swarm` or parallel workers), immediately act as **Coordinator**: split independent tasks into disjoint file-ownership slices (`workspace: "share"` or `"branch"` for authors) and pair every 2–4 authors with a dedicated read/test verifier (`workspace: "inherit"`). Never edit outside assigned ownership and never weaken test assertions.
- **Model & Effort:** Run at maximum reasoning effort (`effortLevel: "max"`, `reasoningEffort: "high"`, `maxThinkingTokens: 65536`, `useAiCredits: true`), pinning frontier thinking models (`claude-opus-4-6-thinking` or best available equivalent).
- **Dynamic Suite Routing:** Use Context7 (`resolve-library-id` / `query-docs`) for FastAPI, LangGraph, MCP SDK v2.3+, `google-genai`, React 19, and Tailwind v4; `graphify` / `understand-anything` / `archify` for structural mapping; `context-mode` for large outputs; `obra-superpowers` TDD & verification-before-completion; `vercel-react-architect` + `unslop` / `impeccable` + live `chrome-devtools` / Playwright QA for frontend craft; and dual `codex-review` + `coderabbit` + `skillspector` / `trivy` / `trufflehog` security gates before completion.
- **Non-Negotiable Rules:** Never invent POs, vendors, ETAs, citations, or hardcoded UI metrics; keep AI strictly for structured JSON evidence extraction while deterministic Python owns all verdicts, confidence scores, CPM passes, Risk Radar, and recovery economics; keep `$0.00/run` offline mode and YuNet privacy blocking intact.

### 3. Immediate Objectives (Confirm Priority With Me or Execute Sequentially/In Parallel)
1. **Verify Baseline & Hygiene:** Confirm `python verify_fixtures.py`, `cd backend; uv run pytest -v`, and `cd frontend; npm run lint; npm run build` pass. Fix `SITELEDGER_TEMP_DIR` handling in `backend/app/privacy.py` and `backend/app/workflow.py` so tests never pollute `backend/data/uploads/` or `backend/data/redacted/`, clean leaked test artifacts, update `.gitignore` / `backend/.gitignore`, and clean duplicate/unused template scaffolding (`backend/src/`, `frontend/src/App.css`, `frontend/src/assets/{hero.png,react.svg,vite.svg}` if unused).
2. **Fix CI & Contract Alignment:** Replace the generic template in `.github/workflows/ci.yml` with SiteLedger's real backend/frontend/fixture CI checks while preserving `.github/workflows/codex-review.yml` and `.coderabbit.yaml`. Check whether a Draft 2020-12 `Result` adapter/validator against `contracts/result.schema.json` and `fixtures/delivery_cases.json` (`F01..F08`) is needed.
3. **Frontend Optimization & Live E2E Verification:** Resolve Vite's 749.84 kB chunk warning via code splitting, add automated frontend tests + live full-stack E2E browser verification (`uvicorn app.main:app --port 8000` + Vite UI across all 6 tabs, 8 demo scenarios, PDF Guard modal, and `/mcp`), and audit accessibility, responsiveness, and zero console/network errors.
4. **Docs, Security Gate & Clean Git Commit:** Add root `README.md` with setup/runbook/architecture, run `codex-review` + security scans (`trivy` / `trufflehog` / `skillspector`), re-run all verification gates after final edits, and prepare a clean commit for Stage 1–3.

First, read `HANDOFF.md`, `.agent/rules/siteledger.md`, `CONTRACTS.md`, and `AGENTS.md`, summarize the current state and your parallel execution plan (or Swarm topology), and either begin with Step 1 or confirm my priority target if ambiguous.
```
