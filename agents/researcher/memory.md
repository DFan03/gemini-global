# Researcher Memory (`<= 40` lines)

- **Workspace KB:** `/home/mini/protein-design/reference/literature/` (`INDEX.md`, `search_log.md`, `papers/`, git-ignored `pdfs/`).
- **Tools:** `agents/carbon-literature/tools/carbon_deepseek.py` (`--dry-run --json` before live/batch `--workers 32`), `scihub-cli <list.txt> --output reference/literature/pdfs --to-md`, `.claude/skills/lit-kb/fetch_oa.py`.
- **Schemas & Firewall:** `agents/carbon-literature/AGENT.md`, `agents/carbon-literature/references/firewall_and_digest_rules.md`, `agents/carbon-literature/templates/extraction_schema.json`.
- **Env:** `~/.gemini/config/deepseek.env` (never echo or copy keys).
- **Key Domain Facts Already Verified:** Harbison 2019 (`A3G3F` `alpha1-6` Gal `~74-76%` folded-back vs `~23-26%` extended); natural `8`-PDB glyco benchmarks (`3U4E, 5T3Z, 4TVP, 9Q09, 4FQC, 3SGK, 3SGJ, 5VU0`).
