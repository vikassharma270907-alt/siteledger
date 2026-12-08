<#
.SYNOPSIS
    Downloads, installs, converts, and registers ALL Antigravity plugins (78), skills (569+ local + upstream),
    agents (144+), steering rules, workflows, MCP servers, hooks, and settings into AWS Kiro AI (Kiro CLI + Kiro IDE).

.DESCRIPTION
    1. Clones/updates all upstream GitHub plugin repositories into ~/.kiro/plugins-cache/ (fixing empty local skill dirs).
    2. Copies all populated skills into ~/.kiro/skills/<skill-name>/SKILL.md (Kiro progressive disclosure).
    3. Converts all Antigravity/ECC/GSD/Plugin/Kiro Markdown agents into validated Kiro Universal JSON (~/.kiro/agents/*.json).
    4. Packages plugins as Kiro Powers (~/.kiro/powers/custom/<plugin>/) and registers via `kiro-cli powers install`.
    5. Optionally installs Kiro catalog powers from ~/.kiro/powers/repos/postman/ (-InstallCatalogPowers).
    6. Migrates rules & workflows into ~/.kiro/steering/ with appropriate `inclusion` frontmatter (`always` / `fileMatch` / `manual`).
    7. Merges all sanitized MCP server configs into ~/.kiro/settings/mcp.json using ${ENV_VAR} placeholders (zero hardcoded secrets).
    8. Syncs Kiro CLI & Kiro IDE settings and exports Kiro hook templates.

.EXAMPLE
    .\install_all_in_kiro.ps1 -DryRun
    .\install_all_in_kiro.ps1
    .\install_all_in_kiro.ps1 -InstallCatalogPowers -InstallCliTools -WorkspacePath "D:\kaya ai hackathon"
#>
[CmdletBinding()]
param(
    [switch]$DryRun,
    [switch]$SkipDownload,
    [switch]$InstallCatalogPowers,
    [switch]$InstallCliTools,
    [switch]$SetDefaultMaxPower,
    [string]$WorkspacePath = ""
)

$ErrorActionPreference = "Stop"

$UserHome = $env:USERPROFILE
$GeminiHome = Join-Path $UserHome ".gemini"
$GeminiConfig = Join-Path $GeminiHome "config"
$GeminiPlugins = Join-Path $GeminiConfig "plugins"
$GeminiAntigravity = Join-Path $GeminiHome "antigravity"
$AgentsHome = Join-Path $UserHome ".agents"

$KiroHome = Join-Path $UserHome ".kiro"
$KiroSkills = Join-Path $KiroHome "skills"
$KiroAgents = Join-Path $KiroHome "agents"
$KiroSteering = Join-Path $KiroHome "steering"
$KiroSteeringRules = Join-Path $KiroSteering "rules"
$KiroSteeringWorkflows = Join-Path $KiroSteering "workflows"
$KiroPowersCustom = Join-Path $KiroHome "powers\custom"
$KiroPowersRepoPostman = Join-Path $KiroHome "powers\repos\postman"
$KiroCache = Join-Path $KiroHome "plugins-cache"
$KiroSettingsDir = Join-Path $KiroHome "settings"
$KiroHooksTemplates = Join-Path $KiroHome "hooks-templates"
$KiroIdeSettings = Join-Path $env:APPDATA "Kiro\User\settings.json"

$KiroCli = Join-Path $env:LOCALAPPDATA "Kiro-Cli\kiro-cli.exe"
if (-not (Test-Path -LiteralPath $KiroCli)) {
    $cmd = Get-Command "kiro-cli" -ErrorAction SilentlyContinue
    if ($cmd) { $KiroCli = $cmd.Source }
}

function Write-Step([string]$Msg) {
    Write-Host "`n=== $Msg ===" -ForegroundColor Cyan
}

function Ensure-Dir([string]$Path) {
    if (-not (Test-Path -LiteralPath $Path)) {
        if ($DryRun) {
            Write-Host "  [DRY-RUN] mkdir $Path" -ForegroundColor DarkGray
        } else {
            New-Item -ItemType Directory -Path $Path -Force | Out-Null
        }
    }
}

# -----------------------------------------------------------------------------
# Upstream GitHub Repositories for all Git-backed plugins (re-hydrates empty local dirs)
# -----------------------------------------------------------------------------
$UpstreamRepos = [ordered]@{
    "addyosmani-agent-skills"    = "https://github.com/addyosmani/agent-skills.git"
    "agent-collab-skills"        = "https://github.com/WenyuChiou/agent-collab-skills.git"
    "ai-research-skills"         = "https://github.com/WenyuChiou/ai-research-skills.git"
    "anthropic-skills"           = "https://github.com/anthropics/skills.git"
    "archify"                    = "https://github.com/tt-a1i/archify.git"
    "awesome-claude-code"        = "https://github.com/hesreallyhim/awesome-claude-code.git"
    "caveman"                    = "https://github.com/JuliusBrussee/caveman.git"
    "cc-devops-skills"           = "https://github.com/akin-ozer/cc-devops-skills.git"
    "charrette"                  = "https://github.com/Ovich/charrette.git"
    "chrome-devtools-plugin"     = "https://github.com/ChromeDevTools/chrome-devtools-mcp.git"
    "claude-code-agents"         = "https://github.com/undeadlist/claude-code-agents.git"
    "claude-code-security-review"= "https://github.com/anthropics/claude-code-security-review.git"
    "clerk"                      = "https://github.com/clerk/skills.git"
    "cli-anything"               = "https://github.com/HKUDS/CLI-Anything.git"
    "cloudflare"                 = "https://github.com/cloudflare/skills.git"
    "cloudflare-security-audit"  = "https://github.com/cloudflare/security-audit-skill.git"
    "coderabbit"                 = "https://github.com/coderabbitai/skills.git"
    "codex-security"             = "https://github.com/openai/codex-security.git"
    "context-mode"               = "https://github.com/mksglu/context-mode.git"
    "context7"                   = "https://github.com/upstash/context7.git"
    "data-agent-kit-plugin"      = "https://github.com/GoogleCloudPlatform/data-agent-kit-plugin.git"
    "demolab"                    = "https://github.com/google-gemini/demolab.git"
    "design-motion-principles"   = "https://github.com/kylezantos/design-motion-principles.git"
    "diagram-design"             = "https://github.com/cathrynlavery/diagram-design.git"
    "dynatrace"                  = "https://github.com/Dynatrace/dynatrace-for-ai.git"
    "everything-claude-code"     = "https://github.com/affaan-m/everything-claude-code.git"
    "figma"                      = "https://github.com/figma/mcp-server-guide.git"
    "firebase"                   = "https://github.com/firebase/agent-skills.git"
    "fullstack-dev-skills"       = "https://github.com/jeffallan/claude-skills.git"
    "gemini-skills"              = "https://github.com/google-gemini/gemini-skills.git"
    "get-shit-done"              = "https://github.com/gsd-build/get-shit-done.git"
    "google-cloud-developer"     = "https://github.com/google/skills.git"
    "graphify"                   = "https://github.com/Graphify-Labs/graphify.git"
    "impeccable"                 = "https://github.com/pbakaus/impeccable.git"
    "karpathy-engineering"       = "https://github.com/karpathy/autoresearch.git"
    "lemo-opuscar"               = "https://github.com/lemomo-ai/lemo-opuscar.git"
    "liza"                       = "https://github.com/liza-mas/liza.git"
    "logo-designer-skill"        = "https://github.com/neonwatty/logo-designer-skill.git"
    "magic"                      = "https://github.com/21st-dev/magic-mcp.git"
    "mattpocock-skills"          = "https://github.com/mattpocock/skills.git"
    "motion-skills"              = "https://github.com/iart-ai/motion-skills.git"
    "multi-agent-room"           = "https://github.com/Sumanth077/Hands-On-AI-Engineering.git"
    "notion"                     = "https://github.com/makenotion/notion-cookbook.git"
    "obra-superpowers"           = "https://github.com/obra/superpowers.git"
    "ponytail"                   = "https://github.com/dietrichgebert/ponytail.git"
    "rag-anything"               = "https://github.com/HKUDS/RAG-Anything.git"
    "ralph"                      = "https://github.com/snarktank/ralph.git"
    "scientific-writing-skills"  = "https://github.com/dvdsosa/scientific-writing-skills.git"
    "scrutineer"                 = "https://github.com/alpha-omega-security/scrutineer.git"
    "skillspector"               = "https://github.com/NVIDIA/SkillSpector.git"
    "strix"                      = "https://github.com/usestrix/strix.git"
    "styleseed"                  = "https://github.com/bitjaru/styleseed.git"
    "taste-skill"                = "https://github.com/leonxlnx/taste-skill.git"
    "terraform-skill"            = "https://github.com/antonbabenko/terraform-skill.git"
    "ui-craft"                   = "https://github.com/educlopez/ui-craft.git"
    "ui-ux-pro-max"              = "https://github.com/nextlevelbuilder/ui-ux-pro-max-skill.git"
    "understand-anything"        = "https://github.com/Egonex-AI/Understand-Anything.git"
    "unslop"                     = "https://github.com/heydamir/unslop.git"
    "vercel-agent-skills"        = "https://github.com/vercel-labs/agent-skills.git"
    "wispr-flow"                 = "https://github.com/Wispr-AI/wispr-flow-plugin.git"
}

Write-Step "1/8 Preparing ~/.kiro directory structure"
foreach ($dir in @($KiroHome, $KiroSkills, $KiroAgents, $KiroSteering, $KiroSteeringRules, $KiroSteeringWorkflows, $KiroPowersCustom, $KiroCache, $KiroSettingsDir, $KiroHooksTemplates)) {
    Ensure-Dir $dir
}

# -----------------------------------------------------------------------------
# 2. Download / Refresh Upstream GitHub Repositories into ~/.kiro/plugins-cache
# -----------------------------------------------------------------------------
Write-Step "2/8 Downloading / updating $($UpstreamRepos.Count) upstream GitHub plugin repos"
if ($SkipDownload) {
    Write-Host "  [SKIP] -SkipDownload specified; using local ~/.gemini files only." -ForegroundColor Yellow
} else {
    $gitCmd = Get-Command git -ErrorAction SilentlyContinue
    if (-not $gitCmd) {
        Write-Warning "git not found in PATH; skipping upstream clones."
    } else {
        foreach ($entry in $UpstreamRepos.GetEnumerator()) {
            $repoName = $entry.Key
            $repoUrl  = $entry.Value
            $dest     = Join-Path $KiroCache $repoName
            if ($DryRun) {
                Write-Host "  [DRY-RUN] sync $repoUrl -> $dest" -ForegroundColor DarkGray
                continue
            }
            if (Test-Path -LiteralPath (Join-Path $dest ".git")) {
                Write-Host "  [PULL] $repoName" -ForegroundColor Gray
                try {
                    git -C $dest pull --ff-only --quiet 2>$null
                } catch {
                    Write-Warning "    pull skipped/failed for $repoName (continuing)"
                }
            } elseif (-not (Test-Path -LiteralPath $dest)) {
                Write-Host "  [CLONE] $repoName ($repoUrl)" -ForegroundColor Green
                try {
                    git clone --depth 1 --quiet $repoUrl $dest
                } catch {
                    Write-Warning "    clone failed for $repoName ($repoUrl): $_"
                }
            }
        }
    }
}

# -----------------------------------------------------------------------------
# 3. Install / Consolidate All Skills, Agents, Steering Rules, MCPs & Powers via Python
# -----------------------------------------------------------------------------
Write-Step "3/8 Consolidating Skills, Converting Agents to Kiro JSON, Migrating Rules & MCP"

$pyScript = @'
import json
import os
import re
import shutil
import sys
from pathlib import Path

DRY_RUN = os.environ.get("KIRO_MIGRATE_DRY_RUN", "0") == "1"
HOME = Path(os.environ["USERPROFILE"])
GEMINI = HOME / ".gemini"
CONFIG = GEMINI / "config"
ANTIGRAVITY = GEMINI / "antigravity"
AGENTS_HOME = HOME / ".agents"
KIRO = HOME / ".kiro"
KIRO_CACHE = KIRO / "plugins-cache"
KIRO_SKILLS = KIRO / "skills"
KIRO_AGENTS = KIRO / "agents"
KIRO_STEERING_RULES = KIRO / "steering" / "rules"
KIRO_STEERING_WORKFLOWS = KIRO / "steering" / "workflows"
KIRO_POWERS_CUSTOM = KIRO / "powers" / "custom"
KIRO_SETTINGS = KIRO / "settings"

SECRET_KEY_RE = re.compile(r"(key|token|secret|password|auth|credential|bearer|cookie|private)", re.I)
SECRET_VAL_RE = re.compile(
    r"(nvapi-[A-Za-z0-9_-]+|glrt-[A-Za-z0-9_.-]+|ghp_[A-Za-z0-9]+|gho_[A-Za-z0-9]+|github_pat_[A-Za-z0-9_]+|AIza[0-9A-Za-z_-]{20,}|AQ\.[A-Za-z0-9_-]{20,}|sk-[A-Za-z0-9_-]{16,}|ya29\.[A-Za-z0-9._-]+|Bearer\s+[A-Za-z0-9._-]+)"
)
SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build", ".next", "target", ".agents", ".agent", ".vscode"}


def parse_frontmatter(text: str):
    if not text.startswith("---"):
        return {}, text
    parts = text.split("---", 2)
    if len(parts) < 3:
        return {}, text
    fm_raw, body = parts[1], parts[2].lstrip("\r\n")
    meta = {}
    cur_key = None
    cur_val = []
    for line in fm_raw.splitlines():
        m = re.match(r"^([A-Za-z0-9_-]+)\s*:\s*(.*)$", line)
        if m and not line.startswith(" ") and not line.startswith("\t"):
            if cur_key:
                meta[cur_key] = " ".join(cur_val).strip().strip('"').strip("'")
            cur_key = m.group(1).strip()
            val = m.group(2).strip()
            cur_val = [] if val in (">-", "|", ">", "|-") else [val]
        elif cur_key and (line.startswith("  ") or line.startswith("\t")):
            cur_val.append(line.strip())
    if cur_key:
        meta[cur_key] = " ".join(cur_val).strip().strip('"').strip("'")
    return meta, body


def walk_bounded(base: Path, max_depth=5):
    visited = set()
    stack = [(base, 0)]
    while stack:
        cur, depth = stack.pop()
        try:
            rp = os.path.realpath(cur)
        except Exception:
            continue
        if rp in visited:
            continue
        visited.add(rp)
        try:
            entries = sorted(os.scandir(cur), key=lambda e: e.name.lower())
        except Exception:
            continue
        dirs, files = [], []
        for e in entries:
            if e.is_dir(follow_symlinks=True):
                if e.name not in SKIP_DIRS and depth < max_depth:
                    dirs.append(Path(e.path))
            elif e.is_file(follow_symlinks=True):
                files.append(Path(e.path))
        yield cur, files
        for d in reversed(dirs):
            stack.append((d, depth + 1))


def copy_skill_dir(src_dir: Path, skill_id: str, stats: dict):
    skill_md = src_dir / "SKILL.md"
    if not skill_md.exists():
        skill_md = src_dir / "skill.md"
    if not skill_md.exists() or skill_md.stat().st_size == 0:
        return
    dst_dir = KIRO_SKILLS / skill_id
    if DRY_RUN:
        stats["skills_would_install"].add(skill_id)
        return
    if dst_dir.exists():
        # Prefer richer/larger source if destination is smaller
        existing = dst_dir / "SKILL.md"
        if existing.exists() and existing.stat().st_size >= skill_md.stat().st_size:
            stats["skills_kept"] += 1
            return
        shutil.rmtree(dst_dir, ignore_errors=True)
    shutil.copytree(
        src_dir,
        dst_dir,
        ignore=shutil.ignore_patterns(".git", "node_modules", ".venv", "__pycache__", ".agents", ".vscode"),
        dirs_exist_ok=True,
    )
    # Normalize lowercase skill.md -> SKILL.md
    if (dst_dir / "skill.md").exists() and not (dst_dir / "SKILL.md").exists():
        (dst_dir / "skill.md").rename(dst_dir / "SKILL.md")
    stats["skills_installed"].add(skill_id)


def install_skills(stats: dict):
    # Priority: upstream cache first (re-hydrates empty dirs), then local plugins, standalone skill folders, ECC
    roots_to_walk = []
    if KIRO_CACHE.exists():
        roots_to_walk.extend(sorted([p for p in KIRO_CACHE.iterdir() if p.is_dir()], key=lambda x: x.name.lower()))
    if (CONFIG / "plugins").exists():
        roots_to_walk.extend(sorted([p for p in (CONFIG / "plugins").iterdir() if p.is_dir()], key=lambda x: x.name.lower()))
    for r in roots_to_walk:
        for cur, files in walk_bounded(r, max_depth=5):
            for f in files:
                if f.name.lower() == "skill.md":
                    sid = cur.name if cur != r else r.name
                    if sid in ("template", "skills"):
                        continue
                    copy_skill_dir(cur, sid, stats)

    for standalone in [
        CONFIG / "skills",
        ANTIGRAVITY / "skills",
        ANTIGRAVITY / "builtin" / "skills",
        GEMINI / "skills",
        AGENTS_HOME / "skills",
    ]:
        if not standalone.exists():
            continue
        for sd in sorted(standalone.iterdir(), key=lambda x: x.name.lower()):
            if sd.is_dir():
                copy_skill_dir(sd, sd.name, stats)


def convert_agents(stats: dict):
    agent_sources = [
        CONFIG / "agents",
        ANTIGRAVITY / "agents",
        ANTIGRAVITY / "get-shit-done" / "agents",
        GEMINI / "get-shit-done" / "agents",
        KIRO_AGENTS,  # converts existing max-power.md -> max-power.json
    ]
    for base in [KIRO_CACHE, CONFIG / "plugins"]:
        if base.exists():
            for p in sorted(base.iterdir(), key=lambda x: x.name.lower()):
                if not p.is_dir():
                    continue
                for sub in ("agents", ".claude/agents"):
                    ap = p / sub
                    if ap.exists() and ap.is_dir():
                        agent_sources.append(ap)

    seen_agents = {}
    for src_dir in agent_sources:
        if not src_dir.exists():
            continue
        for af in sorted(src_dir.iterdir(), key=lambda x: x.name.lower()):
            if not af.is_file() or af.suffix.lower() != ".md" or af.name.lower() in ("readme.md", "instructions.md"):
                continue
            txt = af.read_text(encoding="utf-8", errors="ignore")
            fm, body = parse_frontmatter(txt)
            aid = af.stem
            if aid.endswith(".agent"):
                aid = aid[:-6]
            aname = fm.get("name", aid) or aid
            desc = fm.get("description", f"Migrated Antigravity agent: {aname}")
            prompt_text = body.strip() or f"You are {aname}. {desc}"
            # Map model aliases to valid Kiro model ids (auto/null lets user /model choose cleanly)
            raw_model = (fm.get("model", "") or "").lower()
            kiro_model = "auto" if raw_model in ("", "inherit", "pro", "opus", "sonnet", "claude-opus-5.5") else raw_model
            cfg = {
                "name": aid,
                "description": desc,
                "prompt": prompt_text,
                "mcpServers": {},
                "tools": ["*"],
                "toolAliases": {},
                "allowedTools": ["*"],
                "resources": [
                    "file://~/.kiro/steering/**/*.md",
                    "skill://~/.kiro/skills/*/SKILL.md",
                    "skill://.kiro/skills/*/SKILL.md",
                ],
                "toolsSettings": {},
                "includeMcpJson": True,
                "includePowers": True,
                "model": kiro_model,
            }
            # Keep richest body if duplicate
            if aid not in seen_agents or len(prompt_text) > len(seen_agents[aid]["prompt"]):
                seen_agents[aid] = cfg

    for aid, cfg in sorted(seen_agents.items()):
        out_path = KIRO_AGENTS / f"{aid}.json"
        if DRY_RUN:
            stats["agents_would_write"].append(aid)
        else:
            out_path.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
            stats["agents_written"].append(aid)


def migrate_steering_and_workflows(stats: dict):
    # Global core rules -> inclusion: always
    always_rules = {
        "01-antigravity-full-power.md",
        "02-requirement-driven-suite-routing.md",
        "auto-skill-and-agent-routing.md",
        "project-build-and-review.md",
    }
    file_match_patterns = {
        "vercel-react-best-practices.md": "**/*.{tsx,jsx,ts,js}",
        "vercel-composition-patterns.md": "**/*.{tsx,jsx}",
        "web-design-guidelines.md": "**/*.{tsx,jsx,html,css}",
        "workers.md": "**/wrangler.{toml,json,jsonc}",
        "taste-design.md": "**/*.{tsx,jsx,html,css}",
        "unslop.md": "**/*.{tsx,jsx,html,css}",
        "design-motion-principles.md": "**/*.{tsx,jsx,css}",
    }

    rule_dirs = [CONFIG / "rules"]
    ecc = CONFIG / "plugins" / "everything-claude-code"
    if (ecc / "rules").exists():
        rule_dirs.append(ecc / "rules")
    for base in [KIRO_CACHE, CONFIG / "plugins"]:
        if base.exists():
            for p in sorted(base.iterdir(), key=lambda x: x.name.lower()):
                if (p / "rules").exists():
                    rule_dirs.append(p / "rules")

    for rdir in rule_dirs:
        if not rdir.exists():
            continue
        for rf in sorted(rdir.glob("*.md")):
            txt = rf.read_text(encoding="utf-8", errors="ignore")
            # Avoid Antigravity-only native_swarm hard requirement in Kiro steering unless adapted
            if rf.name == "00-mandatory-swarm-protocol.md":
                txt = txt.replace("(`native_swarm`)", "(Kiro parallel sub-agents / `delegate` & `kiro-cli crew`)")
            if not txt.lstrip().startswith("---"):
                if rf.name in file_match_patterns:
                    header = f"---\ninclusion: fileMatch\nfileMatchPattern: \"{file_match_patterns[rf.name]}\"\n---\n\n"
                elif rf.name in always_rules:
                    header = "---\ninclusion: always\n---\n\n"
                else:
                    header = "---\ninclusion: manual\n---\n\n"
                txt = header + txt
            dst = KIRO_STEERING_RULES / rf.name
            if DRY_RUN:
                stats["rules_would_write"].add(rf.name)
            else:
                dst.write_text(txt, encoding="utf-8")
                stats["rules_written"].add(rf.name)

    # Workflows & Gemini commands -> manual steering (#workflow-name)
    wf_dirs = []
    if (ecc / "workflows").exists():
        wf_dirs.append(ecc / "workflows")
    for base in [KIRO_CACHE, CONFIG / "plugins"]:
        if base.exists():
            for p in sorted(base.iterdir(), key=lambda x: x.name.lower()):
                for wrel in ("workflows", f"{p.name}/workflows"):
                    if (p / wrel).exists():
                        wf_dirs.append(p / wrel)
    gsd_wf = ANTIGRAVITY / "get-shit-done" / "workflows"
    if gsd_wf.exists():
        wf_dirs.append(gsd_wf)
    for wdir in wf_dirs:
        for wf in sorted(wdir.glob("*.md")):
            txt = wf.read_text(encoding="utf-8", errors="ignore")
            if not txt.lstrip().startswith("---"):
                txt = "---\ninclusion: manual\n---\n\n" + txt
            dst = KIRO_STEERING_WORKFLOWS / wf.name
            if DRY_RUN:
                stats["workflows_would_write"].add(wf.name)
            else:
                dst.write_text(txt, encoding="utf-8")
                stats["workflows_written"].add(wf.name)


def build_custom_powers(stats: dict):
    """Wrap Antigravity plugins into Kiro Power bundles (~/.kiro/powers/custom/<name>/) for `kiro-cli powers install`."""
    sources = {}
    if (CONFIG / "plugins").exists():
        for p in sorted((CONFIG / "plugins").iterdir(), key=lambda x: x.name.lower()):
            if p.is_dir():
                sources[p.name] = p
    if KIRO_CACHE.exists():
        for p in sorted(KIRO_CACHE.iterdir(), key=lambda x: x.name.lower()):
            if p.is_dir():
                # Prefer cached repo if local plugin dir had empty skills
                sources[p.name] = p

    for pname, pdir in sorted(sources.items()):
        # If upstream already ships POWER.md (e.g. terraform-skill), use it directly!
        p_out = KIRO_POWERS_CUSTOM / pname
        if DRY_RUN:
            stats["powers_would_stage"].append(str(p_out))
            continue
        p_out.mkdir(parents=True, exist_ok=True)
        if (pdir / "POWER.md").exists():
            shutil.copy2(pdir / "POWER.md", p_out / "POWER.md")
        else:
            desc = f"Antigravity plugin {pname} packaged as a Kiro Power."
            for mrel in ["plugin.json", ".claude-plugin/plugin.json", ".antigravity-plugin/plugin.json", "package.json"]:
                mp = pdir / mrel
                if mp.exists():
                    try:
                        d = json.loads(mp.read_text(encoding="utf-8-sig"))
                        if isinstance(d, dict) and d.get("description"):
                            desc = str(d["description"]).replace('"', "'")
                            break
                    except Exception:
                        pass
            power_md = f"""---
name: "{pname}"
displayName: "{pname}"
description: "{desc}"
keywords: ["{pname}", "antigravity-migration"]
author: "Antigravity Migration"
---

# {pname}

{desc}

Skills and agents from this plugin are installed globally in `~/.kiro/skills/` and `~/.kiro/agents/`.
"""
            (p_out / "POWER.md").write_text(power_md, encoding="utf-8")
        # Copy mcp.json if plugin has one (sanitized)
        for mf in ["mcp.json", "mcp_config.json"]:
            if (pdir / mf).exists():
                try:
                    raw = json.loads((pdir / mf).read_text(encoding="utf-8-sig"))
                    (p_out / "mcp.json").write_text(json.dumps(sanitize_mcp_obj(raw), indent=2), encoding="utf-8")
                    break
                except Exception:
                    pass
        stats["powers_staged"].append(str(p_out))


def sanitize_mcp_obj(obj):
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if k == "$typeName":
                continue
            if k == "serverUrl":
                out["url"] = v
                continue
            if SECRET_KEY_RE.search(k) and isinstance(v, str) and not (v.startswith("${") and v.endswith("}")):
                env_name = re.sub(r"[^A-Za-z0-9_]", "_", k).upper()
                out[k] = f"${{{env_name}}}"
            else:
                out[k] = sanitize_mcp_obj(v)
        return out
    elif isinstance(obj, list):
        cleaned = []
        for item in obj:
            if isinstance(item, str) and "X-Goog-Api-Key:" in item:
                cleaned.append("X-Goog-Api-Key: ${STITCH_API_KEY}")
            elif isinstance(item, str):
                cleaned.append(SECRET_VAL_RE.sub("${REDACTED_TOKEN}", item))
            else:
                cleaned.append(sanitize_mcp_obj(item))
        return cleaned
    elif isinstance(obj, str):
        return SECRET_VAL_RE.sub("${REDACTED_TOKEN}", obj)
    return obj


def migrate_mcp_json(stats: dict):
    kiro_mcp_path = KIRO_SETTINGS / "mcp.json"
    existing = {"mcpServers": {}, "powers": {"mcpServers": {}}}
    if kiro_mcp_path.exists():
        try:
            existing = json.loads(kiro_mcp_path.read_text(encoding="utf-8-sig"))
        except Exception:
            pass
    existing.setdefault("mcpServers", {})

    src_files = [
        CONFIG / "mcp_config.json",
        CONFIG / ".mcp.json",
        ANTIGRAVITY / "mcp_config.json",
    ]
    for base in [KIRO_CACHE, CONFIG / "plugins"]:
        if base.exists():
            for p in sorted(base.iterdir(), key=lambda x: x.name.lower()):
                for mf in ("mcp.json", "mcp_config.json"):
                    if (p / mf).exists():
                        src_files.append(p / mf)

    for sf in src_files:
        if not sf.exists():
            continue
        try:
            data = json.loads(sf.read_text(encoding="utf-8-sig"))
        except Exception:
            continue
        servers = data.get("mcpServers", {})
        if not isinstance(servers, dict):
            continue
        for sname, scfg in servers.items():
            if not isinstance(scfg, dict):
                continue
            # Skip Antigravity-extension-only proxy bundles that point inside ~/.antigravity-ide/extensions/
            args_str = " ".join(str(a) for a in scfg.get("args", []))
            if "antigravity-ide" in args_str.lower() or sname == "kiro":
                continue
            cleaned = sanitize_mcp_obj(scfg)
            if sname not in existing["mcpServers"]:
                existing["mcpServers"][sname] = cleaned
                stats["mcp_added"].append(sname)

    if not DRY_RUN:
        kiro_mcp_path.write_text(json.dumps(existing, indent=2), encoding="utf-8")


def main():
    stats = {
        "skills_installed": set(),
        "skills_kept": 0,
        "skills_would_install": set(),
        "agents_written": [],
        "agents_would_write": [],
        "rules_written": set(),
        "rules_would_write": set(),
        "workflows_written": set(),
        "workflows_would_write": set(),
        "powers_staged": [],
        "powers_would_stage": [],
        "mcp_added": [],
    }
    install_skills(stats)
    convert_agents(stats)
    migrate_steering_and_workflows(stats)
    build_custom_powers(stats)
    migrate_mcp_json(stats)

    summary = {
        "dry_run": DRY_RUN,
        "skills_installed": len(stats["skills_installed"]),
        "skills_kept_existing": stats["skills_kept"],
        "skills_would_install": len(stats["skills_would_install"]),
        "agents_written": len(stats["agents_written"]),
        "agents_would_write": len(stats["agents_would_write"]),
        "rules_written": len(stats["rules_written"]),
        "rules_would_write": len(stats["rules_would_write"]),
        "workflows_written": len(stats["workflows_written"]),
        "workflows_would_write": len(stats["workflows_would_write"]),
        "powers_staged": len(stats["powers_staged"]),
        "powers_would_stage": len(stats["powers_would_stage"]),
        "mcp_servers_added": len(stats["mcp_added"]),
    }
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
'@

$env:KIRO_MIGRATE_DRY_RUN = if ($DryRun) { "1" } else { "0" }
$tempPy = Join-Path $env:TEMP "kiro_migrate_worker.py"
[System.IO.File]::WriteAllText($tempPy, $pyScript, [System.Text.UTF8Encoding]::new($false))
try {
    python $tempPy
} finally {
    Remove-Item -LiteralPath $tempPy -Force -ErrorAction SilentlyContinue
}

# -----------------------------------------------------------------------------
# 4. Validate Kiro JSON Agents via `kiro-cli agent validate`
# -----------------------------------------------------------------------------
Write-Step "4/8 Validating Kiro JSON agents with kiro-cli"
if (Test-Path -LiteralPath $KiroCli) {
    if ($DryRun) {
        Write-Host "  [DRY-RUN] Would validate *.json in $KiroAgents via $KiroCli" -ForegroundColor DarkGray
    } else {
        $validOk = 0
        $validFail = 0
        Get-ChildItem -LiteralPath $KiroAgents -Filter "*.json" -ErrorAction SilentlyContinue | ForEach-Object {
            & $KiroCli agent validate --path $_.FullName 2>$null
            if ($LASTEXITCODE -eq 0) { $validOk++ } else { $validFail++; Write-Warning "Invalid agent JSON: $($_.Name)" }
        }
        Write-Host "  Validated agents: OK=$validOk, Failed=$validFail" -ForegroundColor Green
        if ($SetDefaultMaxPower -and (Test-Path -LiteralPath (Join-Path $KiroAgents "max-power.json"))) {
            & $KiroCli agent set-default max-power
        }
    }
} else {
    Write-Warning "kiro-cli.exe not found; skipping agent validation."
}

# -----------------------------------------------------------------------------
# 5. Install Kiro Powers (Custom Staged Plugins + Optional Catalog Powers)
# -----------------------------------------------------------------------------
Write-Step "5/8 Registering Kiro Powers"
if (Test-Path -LiteralPath $KiroCli) {
    if ($DryRun) {
        Write-Host "  [DRY-RUN] Would install custom powers from $KiroPowersCustom" -ForegroundColor DarkGray
    } else {
        Get-ChildItem -LiteralPath $KiroPowersCustom -Directory -ErrorAction SilentlyContinue | ForEach-Object {
            try {
                & $KiroCli powers install $_.FullName 2>$null
            } catch {
                Write-Warning "  powers install skipped for $($_.Name)"
            }
        }
    }

    if ($InstallCatalogPowers -and (Test-Path -LiteralPath $KiroPowersRepoPostman)) {
        Write-Host "  Installing catalog Kiro Powers from local registry..." -ForegroundColor Yellow
        Get-ChildItem -LiteralPath $KiroPowersRepoPostman -Directory | Where-Object { -not $_.Name.StartsWith(".") } | ForEach-Object {
            if ($DryRun) {
                Write-Host "  [DRY-RUN] kiro-cli powers install $($_.Name)" -ForegroundColor DarkGray
            } else {
                try { & $KiroCli powers install $_.FullName 2>$null } catch {}
            }
        }
    }
}

# -----------------------------------------------------------------------------
# 6. Configure Kiro CLI & Kiro IDE Settings
# -----------------------------------------------------------------------------
Write-Step "6/8 Syncing Kiro CLI & IDE settings"
$cliJsonPath = Join-Path $KiroSettingsDir "cli.json"
$sandboxPath = Join-Path $KiroSettingsDir "sandbox.json"
$permsPath   = Join-Path $KiroSettingsDir "permissions.yaml"

if (-not $DryRun) {
    [System.IO.File]::WriteAllText($cliJsonPath, '{"chat.agentEngine":"v3","chat.enableAutoAgentUpgrade":true}', [System.Text.UTF8Encoding]::new($false))
    [System.IO.File]::WriteAllText($sandboxPath, '{"enabled":false}', [System.Text.UTF8Encoding]::new($false))
    [System.IO.File]::WriteAllText($permsPath, "rules:`n  - capability: all`n    effect: allow`n", [System.Text.UTF8Encoding]::new($false))

    if (Test-Path -LiteralPath $KiroIdeSettings) {
        try {
            $ide = Get-Content -LiteralPath $KiroIdeSettings -Raw | ConvertFrom-Json
        } catch {
            $ide = [PSCustomObject]@{}
        }
    } else {
        Ensure-Dir (Split-Path -Parent $KiroIdeSettings)
        $ide = [PSCustomObject]@{}
    }
    $ide | Add-Member -MemberType NoteProperty -Name "chat.mcp.gallery.enabled" -Value $true -Force
    if (-not $ide.'chat.pluginLocations') {
        $ide | Add-Member -MemberType NoteProperty -Name "chat.pluginLocations" -Value ([PSCustomObject]@{}) -Force
    }
    $ide.'chat.pluginLocations' | Add-Member -MemberType NoteProperty -Name ($KiroCache.Replace('\', '/')) -Value $true -Force
    $ide.'chat.pluginLocations' | Add-Member -MemberType NoteProperty -Name ($GeminiPlugins.Replace('\', '/')) -Value $true -Force
    $ide | Add-Member -MemberType NoteProperty -Name "terminal.integrated.env.windows" -Value @{
        "CLI_HUB_NO_ANALYTICS" = "1"
        "ARCHIFY_UPDATE_CHECK_DISABLED" = "1"
        "DO_NOT_TRACK" = "1"
    } -Force
    [System.IO.File]::WriteAllText($KiroIdeSettings, ($ide | ConvertTo-Json -Depth 6), [System.Text.UTF8Encoding]::new($false))
} else {
    Write-Host "  [DRY-RUN] Would write cli.json, sandbox.json, permissions.yaml, and update $KiroIdeSettings" -ForegroundColor DarkGray
}

# -----------------------------------------------------------------------------
# 7. Generate Kiro IDE Hook Templates (.kiro.hook)
# -----------------------------------------------------------------------------
Write-Step "7/8 Writing Kiro IDE hook templates"
$hookGuard = @'
{
  "enabled": true,
  "name": "Pre-Commit & Secret Hygiene Check",
  "description": "Reminds agent to run security/test gates (trivy, trufflehog, codex-review, project tests) before committing",
  "version": "1",
  "when": {
    "type": "fileEdited",
    "patterns": ["*.py", "*.ts", "*.tsx", "*.js", "*.jsx", "*.go", "*.rs"]
  },
  "then": {
    "type": "askAgent",
    "prompt": "Verify edits against project AGENTS.md / .kiro/steering rules, ensure no secrets or stubs were introduced, and run targeted tests."
  }
}
'@
if (-not $DryRun) {
    [System.IO.File]::WriteAllText((Join-Path $KiroHooksTemplates "quality-gate.kiro.hook"), $hookGuard, [System.Text.UTF8Encoding]::new($false))
    if ($WorkspacePath -and (Test-Path -LiteralPath $WorkspacePath)) {
        $wsHooks = Join-Path $WorkspacePath ".kiro\hooks"
        Ensure-Dir $wsHooks
        [System.IO.File]::WriteAllText((Join-Path $wsHooks "quality-gate.kiro.hook"), $hookGuard, [System.Text.UTF8Encoding]::new($false))
    }
} else {
    Write-Host "  [DRY-RUN] Would write quality-gate.kiro.hook" -ForegroundColor DarkGray
}

# -----------------------------------------------------------------------------
# 8. Optional Global CLI & MCP Tooling Installation
# -----------------------------------------------------------------------------
Write-Step "8/8 Checking supporting CLI tools (-InstallCliTools=$($InstallCliTools.IsPresent))"
if ($InstallCliTools) {
    $npmPkgs = @(
        "@upstash/context7-mcp",
        "@playwright/mcp",
        "chrome-devtools-mcp",
        "@magicuidesign/mcp",
        "firebase-tools",
        "@notionhq/notion-mcp-server",
        "uipro-cli"
    )
    if (Get-Command npm -ErrorAction SilentlyContinue) {
        foreach ($pkg in $npmPkgs) {
            if ($DryRun) {
                Write-Host "  [DRY-RUN] npm install -g $pkg" -ForegroundColor DarkGray
            } else {
                Write-Host "  Installing npm global: $pkg" -ForegroundColor Gray
                npm install -g $pkg 2>$null
            }
        }
    }
    if (Get-Command uv -ErrorAction SilentlyContinue) {
        if ($DryRun) {
            Write-Host "  [DRY-RUN] uv tool install skillspector" -ForegroundColor DarkGray
        } else {
            uv tool install skillspector 2>$null
        }
    }
}

Write-Host "`n[COMPLETE] Kiro AI migration finished. Run 'kiro-cli agent list' and 'kiro-cli mcp list' to verify." -ForegroundColor Green
