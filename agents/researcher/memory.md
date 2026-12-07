# Researcher Memory (`<= 40` lines, Global / Project-Agnostic)

- **Primary Skill:** `~/.gemini/skills/literature-research/SKILL.md` (`references/firewall_and_quote_rules.md`, `resources/extraction_schema.json`).
- **Workspace KB Layout:** `<project_root>/reference/literature/` (`manifest.json`, git-ignored `raw_corpus/`, `extracted/`, `synthesis/`); read `<project_root>/AGENTS.md` and `<project_root>/.agents/memory/researcher.md` for active project redlines and target-specific verified facts.
- **Retrieval & Triage Tools:** `~/.gemini/skills/scihub-cli/SKILL.md` (`scihub-cli <list.txt> --output reference/literature/raw_corpus --to-md`) and `~/.gemini/skills/deepseek-api/SKILL.md` (`~/.gemini/skills/deepseek-api/scripts/deepseek_call.py`, `deepseek-flash` default, up to 64 workers).
- **Env:** `~/.gemini/config/deepseek.env` (never echo, log, or copy keys).
