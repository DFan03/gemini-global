# Scout Memory (`<= 40` lines, Global / Project-Agnostic)

- **Repo Paths:** `<project_root>/docs/tools.md`, `<project_root>/docs/tool_dossiers/`, `~/.gemini/skills/silicon-tool-scout/SKILL.md`, `agents/silicon-scout/{AGENT.md,references/community_sources.md,templates/tool_dossier_template.md}` (see `<project_root>/.agents/memory/scout.md` for project-specific tool bans/approvals).
- **Target Cluster Constraints (`work`):** `glibc 2.31`, no `sudo`, no Docker, HF blocked (`HF_ENDPOINT=https://hf-mirror.com`).
- **Installed Shared Tools:** `RFD4-Proteina` (`v0.0.3` `bc004fe`, `check_annotated_cif.py`), official `AlphaFold 3` (`v3.0.1`), `af3_hall`, `LigandMPNN` / `SolubleMPNN`, `Rosetta 2021.16 -include_sugars -auto_setup_metals`, `tmol 0.2.0` (proteins only — `0` sugars), `OpenMM`, `gmx`, `StaB-ddG`, `ThermoMPNN-D`.
