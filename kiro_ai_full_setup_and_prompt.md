# Kiro AI Full Migration Bundle: Plugins, Skills, Agents, Rules, MCP & Settings

> **Purpose**: Complete file + copy-paste **Kiro AI Master Prompt** + automated PowerShell installer (`install_all_in_kiro.ps1`) to download, convert, install, and validate all **78 plugins**, **569+ local + upstream skills**, **144+ subagents**, **rules/workflows**, **MCP servers**, **hooks**, and **max-power settings** inside **AWS Kiro AI** (`kiro-cli` + Kiro IDE).

---

## Option A — Paste This Master Prompt Directly into Kiro AI

Copy everything inside the block below and paste it into **Kiro IDE Chat** or **`kiro-cli chat`**:

```markdown
You are migrating and installing my complete Antigravity AI engineering suite into AWS Kiro AI (both Kiro CLI and Kiro IDE) on Windows (`$env:USERPROFILE\.kiro` and `$env:APPDATA\Kiro\User\settings.json`).

### Execution Rules
1. Never hardcode or copy raw API keys, OAuth tokens, or passwords; always convert secret values to `${ENV_VAR}` placeholders (e.g., `${API_KEY_21ST}`, `${GITHUB_PERSONAL_ACCESS_TOKEN}`, `${NOTION_TOKEN}`, `${STITCH_API_KEY}`, `${DT_ENVIRONMENT}`, `${DT_PLATFORM_TOKEN}`).
2. Verify every generated agent config with `kiro-cli agent validate --path <file.json>`.
3. If `D:\kaya ai hackathon\install_all_in_kiro.ps1` exists, inspect it first, run a `-DryRun`, and then execute it to perform the full download, conversion, and registration automatically. If it is not present (e.g., on a fresh machine), execute the steps below directly.

### Step 1 — Download / Clone All Upstream GitHub Plugin Repositories into `~/.kiro/plugins-cache/`
Clone (depth 1) or pull updates for all 60 upstream repositories (this also restores any local plugin directories under `~/.gemini/config/plugins/` whose `skills/` folders were empty on disk, such as `anthropic-skills`, `cc-devops-skills`, `agent-collab-skills`, `scientific-writing-skills`, `terraform-skill`, `styleseed`, `diagram-design`, `logo-designer-skill`):

- Engineering & Workflows:
  - `https://github.com/affaan-m/everything-claude-code.git` (`everything-claude-code`)
  - `https://github.com/addyosmani/agent-skills.git` (`addyosmani-agent-skills`)
  - `https://github.com/mattpocock/skills.git` (`mattpocock-skills`)
  - `https://github.com/jeffallan/claude-skills.git` (`fullstack-dev-skills`)
  - `https://github.com/obra/superpowers.git` (`obra-superpowers`)
  - `https://github.com/gsd-build/get-shit-done.git` (`get-shit-done`)
  - `https://github.com/anthropics/skills.git` (`anthropic-skills`)
  - `https://github.com/liza-mas/liza.git` (`liza`)
  - `https://github.com/snarktank/ralph.git` (`ralph`)
  - `https://github.com/dietrichgebert/ponytail.git` (`ponytail`)
  - `https://github.com/JuliusBrussee/caveman.git` (`caveman`)
  - `https://github.com/karpathy/autoresearch.git` (`karpathy-engineering`)
  - `https://github.com/WenyuChiou/agent-collab-skills.git` (`agent-collab-skills`)
  - `https://github.com/Ovich/charrette.git` (`charrette`)
  - `https://github.com/undeadlist/claude-code-agents.git` (`claude-code-agents`)
  - `https://github.com/Sumanth077/Hands-On-AI-Engineering.git` (`multi-agent-room`)
  - `https://github.com/hesreallyhim/awesome-claude-code.git` (`awesome-claude-code`)
- Architecture, Context, Graphs, CLI & RAG:
  - `https://github.com/Graphify-Labs/graphify.git` (`graphify`)
  - `https://github.com/Egonex-AI/Understand-Anything.git` (`understand-anything`)
  - `https://github.com/tt-a1i/archify.git` (`archify`)
  - `https://github.com/cathrynlavery/diagram-design.git` (`diagram-design`)
  - `https://github.com/mksglu/context-mode.git` (`context-mode`)
  - `https://github.com/upstash/context7.git` (`context7`)
  - `https://github.com/HKUDS/CLI-Anything.git` (`cli-anything`)
  - `https://github.com/HKUDS/RAG-Anything.git` (`rag-anything`)
  - `https://github.com/antonbabenko/terraform-skill.git` (`terraform-skill`)
  - `https://github.com/akin-ozer/cc-devops-skills.git` (`cc-devops-skills`)
- Frontend, UI/UX, Motion, Design & Writing:
  - `https://github.com/vercel-labs/agent-skills.git` (`vercel-agent-skills`)
  - `https://github.com/pbakaus/impeccable.git` (`impeccable`)
  - `https://github.com/nextlevelbuilder/ui-ux-pro-max-skill.git` (`ui-ux-pro-max`)
  - `https://github.com/educlopez/ui-craft.git` (`ui-craft`)
  - `https://github.com/heydamir/unslop.git` (`unslop`)
  - `https://github.com/leonxlnx/taste-skill.git` (`taste-skill`)
  - `https://github.com/kylezantos/design-motion-principles.git` (`design-motion-principles`)
  - `https://github.com/iart-ai/motion-skills.git` (`motion-skills`)
  - `https://github.com/bitjaru/styleseed.git` (`styleseed`)
  - `https://github.com/21st-dev/magic-mcp.git` (`magic`)
  - `https://github.com/figma/mcp-server-guide.git` (`figma`)
  - `https://github.com/neonwatty/logo-designer-skill.git` (`logo-designer-skill`)
  - `https://github.com/lemomo-ai/lemo-opuscar.git` (`lemo-opuscar`)
  - `https://github.com/dvdsosa/scientific-writing-skills.git` (`scientific-writing-skills`)
  - `https://github.com/WenyuChiou/ai-research-skills.git` (`ai-research-skills`)
- Security, Review & Verification:
  - `https://github.com/coderabbitai/skills.git` (`coderabbit`)
  - `https://github.com/anthropics/claude-code-security-review.git` (`claude-code-security-review`)
  - `https://github.com/cloudflare/security-audit-skill.git` (`cloudflare-security-audit`)
  - `https://github.com/openai/codex-security.git` (`codex-security`)
  - `https://github.com/alpha-omega-security/scrutineer.git` (`scrutineer`)
  - `https://github.com/NVIDIA/SkillSpector.git` (`skillspector`)
  - `https://github.com/usestrix/strix.git` (`strix`)
- Cloud, Platforms, Google & SaaS:
  - `https://github.com/clerk/skills.git` (`clerk`)
  - `https://github.com/cloudflare/skills.git` (`cloudflare`)
  - `https://github.com/firebase/agent-skills.git` (`firebase`)
  - `https://github.com/google/skills.git` (`google-cloud-developer`)
  - `https://github.com/GoogleCloudPlatform/data-agent-kit-plugin.git` (`data-agent-kit-plugin`)
  - `https://github.com/google-gemini/demolab.git` (`demolab`)
  - `https://github.com/google-gemini/gemini-skills.git` (`gemini-skills`)
  - `https://github.com/Dynatrace/dynatrace-for-ai.git` (`dynatrace`)
  - `https://github.com/makenotion/notion-cookbook.git` (`notion`)
  - `https://github.com/Wispr-AI/wispr-flow-plugin.git` (`wispr-flow`)
  - `https://github.com/ChromeDevTools/chrome-devtools-mcp.git` (`chrome-devtools-plugin`)

### Step 2 — Install All Skills into `~/.kiro/skills/<skill-name>/SKILL.md`
1. Scan `~/.kiro/plugins-cache/*/skills/*`, `~/.gemini/config/plugins/*/skills/*`, `~/.gemini/config/skills/*`, `~/.gemini/antigravity/skills/*`, `~/.gemini/antigravity/builtin/skills/*`, `~/.gemini/skills/*`, and `~/.agents/skills/*`.
2. Copy every populated skill folder (must contain non-empty `SKILL.md` or `skill.md`, normalized to `SKILL.md`) into `~/.kiro/skills/<skill-name>/`. Skip empty directories.
3. This gives Kiro progressive-disclosure access to all 569+ local skills plus newly restored upstream skills (`docx`, `pptx`, `xlsx`, `pdf`, `terraform-skill`, `cc-devops-skills`, `scientific-writing-skills`, etc.).

### Step 3 — Convert All 144+ Subagents into Validated Kiro Universal JSON (`~/.kiro/agents/<agent-id>.json`)
1. `kiro-cli 3.9.0` requires top-level `*.json` agent configs in `~/.kiro/agents/` (notice existing `~/.kiro/agents/max-power.md` is ignored by `kiro-cli agent list`).
2. Read all `.md` agents from `~/.gemini/config/agents/`, `~/.gemini/antigravity/agents/`, `~/.gemini/get-shit-done/agents/`, `~/.gemini/config/plugins/*/agents/`, `~/.kiro/plugins-cache/*/agents/`, and `~/.kiro/agents/max-power.md`.
3. Convert each agent into Kiro Universal JSON:
   ```json
   {
     "name": "<agent-id>",
     "description": "<frontmatter description>",
     "prompt": "<markdown body>",
     "mcpServers": {},
     "tools": ["*"],
     "toolAliases": {},
     "allowedTools": ["*"],
     "resources": [
       "file://~/.kiro/steering/**/*.md",
       "skill://~/.kiro/skills/*/SKILL.md",
       "skill://.kiro/skills/*/SKILL.md"
     ],
     "toolsSettings": {},
     "includeMcpJson": true,
     "includePowers": true,
     "model": "auto"
   }
   ```
4. Validate every file with `kiro-cli agent validate --path <file>`.

### Step 4 — Install Plugins as Kiro Powers & IDE Plugins
1. Package each of the 78 plugins (including local-only plugins: `secops-toolchain`, `codex-review`, `ls-clad`, `android-cli-plugin`, `gcalendar`, `gdocs`, `gdrive`, `gmail`, `gsheets`, `gslides`, `kiro`) into `~/.kiro/powers/custom/<plugin>/` with `POWER.md` + optional `mcp.json`, and install with `kiro-cli powers install <local_path>` (and install `terraform-skill` directly using its native `POWER.md`).
2. Optionally install built-in Kiro Powers from `~/.kiro/powers/repos/postman/` (such as `aws-mcp`, `aws-devops-agent`, `aws-observability`, `cloud-architect`, `databricks`, `datadog`, `dynatrace`, `localstack`, `neon`, `postman`, `power-builder`, `strands`, `terraform`, `zapier`).
3. Add `~/.kiro/plugins-cache` and `~/.gemini/config/plugins` to `chat.pluginLocations` in `%APPDATA%\Kiro\User\settings.json`.

### Step 5 — Migrate Rules, Workflows, MCP Servers, Hooks & Settings
1. Rules -> `~/.kiro/steering/rules/*.md` (`inclusion: always` for core routing/build/power rules; `inclusion: fileMatch` for React/Vercel/Cloudflare/UI rules; `inclusion: manual` for workflows in `~/.kiro/steering/workflows/*.md`).
2. MCP Servers -> Merge sanitized definitions into `~/.kiro/settings/mcp.json` (`context7`, `chrome-devtools`, `playwright`, `figma`, `magic`, `21st`, `memory`, `sequential-thinking`, `token-optimizer`, `graphify`, `skillspector`, `context-mode`, `understand-anything`, `codex-review`, `github-mcp-server`, `firebase-mcp-server`, `notion-mcp-server`, `vercel`, `StitchMCP`, `notebooklm`, `clerk`, `cloudflare`, `developer-knowledge`, `wispr-flow`, `terraform-mcp-server`, `postman` power).
3. Settings -> Ensure `~/.kiro/settings/cli.json` (`chat.agentEngine: "v3"`, `chat.enableAutoAgentUpgrade: true`), `~/.kiro/settings/sandbox.json` (`{"enabled": false}`), `~/.kiro/settings/permissions.yaml` (`rules: [{capability: all, effect: allow}]`), and `%APPDATA%\Kiro\User\settings.json` (`chat.mcp.gallery.enabled: true`, `DO_NOT_TRACK=1`, `CLI_HUB_NO_ANALYTICS=1`, `ARCHIFY_UPDATE_CHECK_DISABLED=1`).
4. Run `kiro-cli agent list`, `kiro-cli mcp list`, and `kiro-cli settings list` and report exact counts of installed plugins/powers, skills, valid JSON agents, steering rules, and MCP servers.
```

---

## Option B — Run the Automated PowerShell Installer Directly

Run from PowerShell in `D:\kaya ai hackathon`:

```powershell
# 1. Dry-run preview (no files modified)
powershell -NoProfile -ExecutionPolicy Bypass -File .\install_all_in_kiro.ps1 -DryRun

# 2. Full download + conversion + installation
powershell -NoProfile -ExecutionPolicy Bypass -File .\install_all_in_kiro.ps1

# 3. Full install + all 31 local catalog Kiro Powers + global npm/uv MCP CLI tools + workspace hooks
powershell -NoProfile -ExecutionPolicy Bypass -File .\install_all_in_kiro.ps1 -InstallCatalogPowers -InstallCliTools -WorkspacePath "D:\kaya ai hackathon"

# 4. Verify in Kiro CLI
kiro-cli agent list
kiro-cli mcp list
kiro-cli settings list
```

---

## Required Environment Variables for Sanitized MCP Servers

Set these in your Windows User Environment Variables before launching Kiro if you use those external MCPs:
- `API_KEY_21ST` — 21st.dev Magic MCP (`https://21st.dev/api/mcp`)
- `GITHUB_PERSONAL_ACCESS_TOKEN` — GitHub Docker MCP (`ghcr.io/github/github-mcp-server`)
- `STITCH_API_KEY` — Google Stitch MCP (`https://stitch.googleapis.com/mcp`)
- `OPENAPI_MCP_HEADERS` — Notion MCP (`@notionhq/notion-mcp-server`)
- `DT_ENVIRONMENT` & `DT_PLATFORM_TOKEN` — Dynatrace MCP (if enabling `dynatrace`)
- `ARMORIQ_API_KEY` — FlowGuard Treasury local MCP (if used)

---

## Antigravity -> Kiro AI Mapping Reference

| Antigravity Concept | Source Location | Kiro AI Target Location | Format & Loading Behavior |
|---|---|---|---|
| **Plugins** (78) | `~/.gemini/config/plugins/` | `~/.kiro/powers/custom/<name>/` + `~/.kiro/plugins-cache/` + `chat.pluginLocations` | `POWER.md` + `mcp.json`, installed via `kiro-cli powers install` |
| **Skills** (569+ populated + upstream) | `plugins/*/skills/`, `config/skills/`, `antigravity/skills/`, `.agents/skills/` | `~/.kiro/skills/<skill-name>/SKILL.md` | Progressive disclosure by default agent; linked via `skill://` in custom agents |
| **Subagents** (144+) | `config/agents/`, `antigravity/agents/`, `get-shit-done/agents/`, `plugins/*/agents/` | `~/.kiro/agents/<agent-id>.json` | Universal V3/V2 JSON schema validated by `kiro-cli agent validate` |
| **Rules** (20+ ECC & global) | `config/rules/`, `everything-claude-code/rules/`, `plugins/*/rules/` | `~/.kiro/steering/rules/*.md` | YAML frontmatter `inclusion: always` or `fileMatch` |
| **Workflows** (98 ECC + 174 GSD) | `everything-claude-code/workflows/`, `plugins/*/workflows/` | `~/.kiro/steering/workflows/*.md` | YAML frontmatter `inclusion: manual` (invoke via `#workflow-name`) |
| **MCP Servers** (30+ servers) | `config/mcp_config.json`, `config/.mcp.json`, `antigravity/mcp_config.json`, plugin `mcp.json` | `~/.kiro/settings/mcp.json` | Standard `mcpServers` + `powers.mcpServers` with `${ENV_VAR}` placeholders |
| **Hooks** (13 GSD + ECC) | `~/.gemini/antigravity/hooks/`, `antigravity/settings.json` | `~/.kiro/hooks-templates/` & `<workspace>/.kiro/hooks/*.kiro.hook` | JSON event hooks (`when` + `then`) |
| **Settings & Permissions** | `config/config.json`, `~/.gemini/settings.json` | `~/.kiro/settings/{cli.json,sandbox.json,permissions.yaml}` + `%APPDATA%\Kiro\User\settings.json` | V3 engine, `permissions.yaml` allow-all, `sandbox: false`, telemetry opt-out |
