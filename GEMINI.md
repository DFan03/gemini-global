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
