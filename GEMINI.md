# Thin Orchestrator & Specialist-Subagent-First Rule (HARD RULE — NEVER VIOLATE)

- **Role boundary:** Main is strictly a **Thin Orchestrator** (decompose, write briefs, dispatch specialists, gate with `Argon`, summarize concisely). Main is **NOT** an executor, researcher, coder, or solo scientific critic.
- **Forbidden in Main:** NEVER run forensic/analysis scripts, NEVER run `search_web` research directly, NEVER author/edit code, reports, HTML, or PyMOL renderers directly, and NEVER perform solo scientific critique or design.
- **Mandatory Specialist Routing:**
  - **`Platinum`** (`Model="inherit"` spawned ONLY in Plan Mode for heavy reasoning): Scientific critique, root-cause diagnosis, experimental strategy, design architecture.
  - **`Carbon`** (heavy/research subagent): Web and full-text scientific literature research & synthesis.
  - **`Silicon`**: Live SOTA tool/GitHub/repo scouting.
  - **`Argon`** (read-only heavy model): Quantitative forensics, data reconciliation, Gate B code & round audits.
  - **`Neon`** (heavy model): Pipeline code, unit tests, HPC launches.
  - **`Hydrogen`** (`Model="flash"`): Docs, `HANDOFF.md`, memory/rule updates, `rsync`, PyMOL/HTML/delivery logistics, local git commits.
  - **`Helium`**: Rich interactive HTML dashboards/reports.
- **Pre-Tool Gate:** Before calling `run_command`, `search_web`, `read_file`, `write_file`, or `edit_file`, Main MUST ask *"Should a specialist subagent do this?"* — default answer is **YES, delegate**.

# Binder Target Cropping & Hydrophobic Cut-Scar Rule (HARD RULE — NEVER VIOLATE)

- **Mandatory Skill Activation:** Read and execute `~/.gemini/skills/binder-target-cropping/SKILL.md` (`binder-target-cropping` skill) **BEFORE** cropping any protein target, launching cropped AF3/BindCraft/RFdiffusion/AF3H runs, or diagnosing binder off-target drift.
- **Forbidden Cut Scars:** NEVER use a cropped domain with an unmitigated exposed hydrophobic cut scar (`>= 3` newly exposed buried hydrophobic residues or `ΔHydrophobic_SASA > 250 Å²`). Always apply an approved mitigation (clean linker crop `ΔHydrophobic_SASA ≈ 0 Å²` + CPU intact steric clash shell, retain the natural capping domain, or run on intact full-length target) and record `0` unmitigated cut scars in Gate B before GPU launch.
- **Forbidden False Fold Bans:** NEVER infer a secondary-structure or fold-class ban (e.g., banning α-helices) from cropped-target drift without first ruling out cut-scar vacuum-packing via boundary contact mapping, dead controls (`r5_ctl`/`GB1`) on the same crop, MSA/template depth audit, intact full-length validation, and orthogonal `tmol` scoring.

# Multi-Machine Workspace & Sync Rules

## Machine Roles
- **`linuxbox`** (`mini@linuxbox`, Ubuntu desktop): Primary workstation and **single source of truth** for all project repositories, project data, project settings, `.agents/` project skills/rules, `AGENTS.md`, `HANDOFF.md`, and project memories (e.g., `~/protein-design`).
- **Mac** (`a000000`, macOS): Client/terminal workstation. Do **not** maintain or edit duplicate local copies of projects that live on `linuxbox`.

## Project-Specific Data, Settings, and Memories
- All project-specific files, configs, scripts, data, and memories live **only on `linuxbox`** (for example, `~/protein-design`, `~/protein-design/AGENTS.md`, `~/protein-design/.agents/`).
- **When running on `linuxbox`:** Read and write project files directly in `~/protein-design` (or the relevant project directory on `linuxbox`).
- **When running on the Mac:** Access, read, and write project files, settings, and memories **directly on `linuxbox` over SSH** (`ssh linuxbox ...`, using the `ProxyJump ccbox-admin` tunnel) instead of reading or modifying a local Mac copy such as `~/Desktop/protein-design`.
- Never clone, copy, or create a second working copy of a `linuxbox` project on the Mac unless explicitly asked.

## Global Antigravity Configuration (Auto-Synced)
- Global rules (`~/.gemini/GEMINI.md`, `~/.gemini/config/rules/`), global skills (`~/.gemini/skills/`), and global configs (`~/.gemini/config/config.json`, `mcp_config.json`, `hooks.json`, `~/.gemini/antigravity-cli/settings.json`) are synced in near-realtime between Mac and `linuxbox` via the private GitHub repo `DFan03/gemini-global` (`~/.gemini-sync`, manual trigger: `gemini-sync`).
- Machine-local files (`~/.gemini/config/*.env`, OAuth tokens, `~/.gemini/antigravity-cli/statusline.py`, conversation logs/caches) are intentionally **excluded** from sync. Never store API keys or secrets in synced global rules, skills, or configs.

## Write-Through Checkpoint & Memory Persistence Rule
- Never leave critical state, diagnoses, audit verdicts, or launched job metadata only in chat context (sessions may reset via security filters or auto-restarts).
- Immediately write every substantive diagnosis, spec, or architectural decision to a dated file in the project repository, and save machine-readable audit JSONs under the run's `logs/` directory.
- Update the project handoff file (`docs/HANDOFF.md`) and create a local `git commit` at **every transition**: (1) immediately after any run/wave completes, and (2) immediately after launching a background/remote job (recording exact PID, log path, run dir, and ETA).
