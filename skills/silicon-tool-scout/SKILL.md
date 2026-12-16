---
name: silicon-tool-scout
description: >-
  Scout external protein-design tools, GitHub repositories, MCP servers, and
  community agent skills, or compile code-and-paper verified tool dossiers
  (docs/tool_dossiers/<tool>.md with exact file:line CLI/YAML tables, full-text
  paper workflows, repo-vs-paper diffs, and licence checks) per CLAUDE.md Rule 6.
---

# Silicon Tool & Community Scout Skill (`Si`)

## Procedure
1. **Load Charter & References:**
   - Read [AGENT.md](~/.gemini/skills/silicon-tool-scout/references/agent_guide.md) and [community_sources.md](~/.gemini/skills/silicon-tool-scout/references/community_sources.md).
   - Check `docs/tools.md` and `docs/tool_dossiers/` to see what is already audited and installed on `work`.
2. **Select Model & Operating Mode:**
   - **Broad Scouting & Phase 0 Live SOTA Tool-Picking (`flash`):** Enforce the **Dual-Breadth Search Mandate (User Decision 2026-11-24)** — never restrict searches to big-name orgs, and never inherit stale tool defaults (`RFD3`/`AF2`) from static skills. Always run recent GitHub repo/commit/release sweeps across **BOTH Tier-1 orgs** (Baker Lab/IPD/RosettaCommons, NVIDIA BioNeMo, Anthropic, DeepMind) **AND smaller/specialist academic labs** via targeted domain keywords (glycobiology, interface scoring, physics, solubility — e.g., `ReGlyco`, `GlycoShape`, `ipSAE`). Read full `SKILL.md` + `scripts/*`, pin exact 40-char commit SHAs, check `work` constraints (`glibc 2.31`, no `sudo`, no Docker, `HF_ENDPOINT=https://hf-mirror.com`), and **never run install scripts**.
   - **Tool Dossier Compilation (`inherit`, NEVER DeepSeek — `CLAUDE.md` Rule 6):** Required before any tool is configured or run.
3. **Compile `docs/tool_dossiers/<tool>.md` (Mode 2 Checklist):**
   - Confirm reading list (pinned repo SHA + full-text paper/SI) before starting.
   - Copy [tool_dossier_template.md](~/.gemini/skills/silicon-tool-scout/templates/tool_dossier_template.md) to `docs/tool_dossiers/<tool>.md`.
   - **Code level:** Read CLI parsers (`argparse`/`hydra`/`clap`), default YAML/structs, `examples/`, and `LICENSE`/weights card in full. Document every option with exact `source file:line` and mark campaign recommendations as `[SUGGESTION]`. Flag any remote-fetch flags (`--uniprot`, `--pdb-id`, hosted APIs) as **DO NOT USE**.
   - **Paper level:** Read full text + Methods + SI (HTML/PMC/arXiv text before PDFs; never abstract-only). Cite sections/pages, grep-verify quoted thresholds, and populate the **Repo-vs-Paper Discrepancies** table.
   - **Completeness:** Include bold `STATUS: SUGGESTION` decision line at top, **Licence & Weights Check**, **Open Questions for the Human Check**, and explicit **`READ` vs `NOT read`** lists.
4. **Validate & Return:**
   - Confirm zero company target terms (`P28175`, Factor C, `MS_STANDARD`) were queried externally or written into public search examples, and zero server IP/location strings appear in the dossier.
   - Start reply with `DONE` / `DONE_WITH_CONCERNS` (`<= 10` lines) and remind `Main` / `Hydrogen` to add a pointer in `docs/tools.md` after human check.
