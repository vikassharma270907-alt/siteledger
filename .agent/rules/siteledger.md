# SiteLedger Non-Negotiable Engineering & Safety Invariants

1. **Architecture Invariant:** Multimodal AI models ONLY extract and cite unstructured evidence into strict JSON candidates. Pure deterministic Python computes ALL PO/CSI compliance verdicts, evidence/confidence scores, CPM forward/backward passes, Breaking-Point Risk Radar, and recovery economics.
2. **MCP Python SDK v2.3+ (`mcp[cli]>=2.3.0`):**
   - MUST import `from mcp.server import MCPServer` (NEVER `FastMCP`).
   - Pass transport options ONLY to `mcp.run()` or `mcp.streamable_http_app(streamable_http_path="/")`, NEVER to `MCPServer(...)`.
   - When mounted in FastAPI at `/mcp`, MUST enter `async with mcp.session_manager.run():` inside FastAPI's `lifespan` and add `CORSMiddleware(..., expose_headers=["Mcp-Session-Id"])`.
   - Accept opaque fixture/artifact IDs from a local artifact registry rather than arbitrary URLs or raw filesystem paths.
   - Verify MCP end-to-end using a separate client (`async with Client(mcp) as client:`), NOT by calling Python functions directly.
   - Demonstrate standard MCP interoperability; NEVER claim live connectivity to Kaya AI's private Amber instance.
3. **Google GenAI SDK (`google-genai`):**
   - MUST use `from google import genai` and `from google.genai import types` (NEVER deprecated `google-generativeai`).
   - Model read from env `GEMINI_MODEL` defaulting to `gemini-3.8-flash` (or `gemini-3.5-flash-lite`). NEVER use deprecated `gemini-2.5-flash`, `3.5-flash`, or `3.7-flash`.
   - MUST run cleanly in `$0.00/run` **Offline Deterministic Mode** whenever `mode="offline"` or `GEMINI_API_KEY` is unset. Keep fallbacks visible; never silently return fake mocked outputs.
4. **LangGraph Durable Approvals & Advisory Posture (`langgraph>=1.2.25`, `langgraph-checkpoint-sqlite>=3.1.3`):**
   - SiteLedger is advisory: all NCR/RFI actions are local simulated drafts. NEVER send external vendor emails, mutate the baseline schedule, or publish automatically.
   - Side effects (local NCR/RFI draft commits) MUST run strictly downstream of `interrupt()`.
   - Every committed action MUST persist inside a SHA-256 hash-chained SQLite WAL audit table with `UNIQUE(idempotency_key)` + `INSERT OR IGNORE` (rejecting payload mismatch on duplicate key), verified across a simulated process restart.
   - Approver identity MUST come from trusted local session/config, never a model-supplied string.
5. **Kaya Track 02 Privacy & Anti-Fabrication:**
   - Equipment-only photos, synthetic fixtures, synthetic voices, and anonymized role/device IDs ONLY (`ROLE-SUPT-01`, `DEV-GATE-02`). Zero real people recorded, tracked, or identified.
   - On-device OpenCV `cv2.FaceDetectorYN` (YuNet) MUST run BEFORE any external API call: blur synthetic test faces locally for defense-in-depth and set `privacy_blocked=True` to block unredacted/ambiguous person-containing photos from external network calls.
   - NEVER invent POs, vendors, model numbers, ETAs, citations, benchmarks, or cosmetic hardcoded UI metrics/timers. Unknown tags MUST emit `UNMATCHED` with `needs_human=True`.
6. **Swarm Discipline:**
   - Workers MUST NEVER modify files outside their assigned ownership.
   - Workers MUST NEVER delete or weaken test assertions to make tests pass.
