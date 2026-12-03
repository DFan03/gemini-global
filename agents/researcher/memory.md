# Researcher Memory (`<= 40` lines, Global / Project-Agnostic)

- **Workspace KB:** `<project_root>/reference/literature/` (`INDEX.md`, `search_log.md`, `papers/`, git-ignored `pdfs/`); check `<project_root>/.agents/memory/researcher.md` for target-specific verified facts.
- **Tools:** `agents/carbon-literature/tools/carbon_deepseek.py` (`--dry-run --json` before live/batch `--workers 32`), `scihub-cli <list.txt> --output reference/literature/pdfs --to-md`, `.claude/skills/lit-kb/fetch_oa.py`, `~/.gemini/skills/carbon-lit-researcher/SKILL.md`.
- **Schemas & Firewall:** `agents/carbon-literature/AGENT.md`, `agents/carbon-literature/references/firewall_and_digest_rules.md`, `agents/carbon-literature/templates/extraction_schema.json`.
- **Env:** `~/.gemini/config/deepseek.env` (never echo or copy keys).
