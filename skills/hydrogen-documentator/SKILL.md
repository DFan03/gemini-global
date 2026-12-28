---
name: hydrogen-documentator
description: Author and maintain TSV-verified scientific reports (*_REPORT.md), README.md <-> TASK.md living reports, compact UTC docs/HANDOFF.md (<=80 lines), bilingual EN/ZH wet-lab handover packages, and fast-path file/delivery logistics (mv, cp, rsync).
---

# Hydrogen Documentator Skill

## Model & Parallel Fan-Out Rules
- **MODEL NAMING LAW (PI decision `2026-11-30`, updated `2026-12-21`):** **NEVER pass legacy `pro` / `flash` / `inherit` / `flash_lite` aliases to `invoke_subagent`.** Aliases mis-resolve (`pro` -> `gemini-4-hydrogen-tiered-xhigh`, `flash` -> `gemini-4-hydrogen-tiered-high`, wrong family; `inherit` in Execution copies `Writer`, `GOV-01`). Always pass explicit model ids matching `~/.gemini/agents/<role>/settings.json`: **`Gemini Carbon (High)`** (`gemini-4-carbon-high`) = new-run/wave planning & expensive-decision pre-execution audits (w/ unlimited `Helium` helpers); **`Gemini Neon (High)`** (`gemini-4-neon-high`) = Main Orchestrator & routine `Auditor`/`Scientist`; **`Gemini Helium (High)`** (`gemini-helium-high`) = `Coder` default for demanding coding/engineering & high-judgement writing; **`Gemini Helium (Medium)`** (`gemini-helium-medium`) = `Writer` (default), `Illustrator`, `Researcher`, `Scout`; **`Gemini Helium (Low)`** (`gemini-helium-low`) = mechanical ops, `Watcher`, `it`. **HARD CEILING: `high` (no `*-xhigh` or `*-tiered-*`).**
- **Parallel Fan-Out Rule for Writing & Deliverables (User Decision 2026-11-24):** Split independent deliverables across concurrent explicit `Gemini Helium (Low/Medium)` workers operating on disjoint files instead of serializing inside one agent (e.g., `Writer #1` on `gemini-helium-low` for packaging/`rsync`, `Writer #2` on `gemini-helium-medium` for Markdown reports / `HANDOFF.md`, and `Illustrator` on `gemini-helium-medium` for HTML dashboards).

## When to Activate
Activate whenever creating or updating `docs/HANDOFF.md`, `README.md`, `docs/*_REPORT.md`, `results/**/*_REPORT.md`, `docs/tools.md`, regenerating wet-lab handover deliverables into the canonical plane **`work:/data/dongli/protein-design/<project>/deliverables/`** (`{html,pymol,reports,orders,briefs}/`; legacy `ready_to_test/` historical only), or executing **File & Delivery Logistics** (`mv`, `cp`, `rsync` of deliverables/archives; strictly owned by **Writer**, never **Coder**).

## Procedure
0. **Fast-Path Rule for Pure File & Delivery Logistics (User Decision 2026-11-24):**
   - If the task is strictly moving files, organizing folders/archives, or syncing deliveries (`mv`, `cp`, `rsync` across `work:/data/dongli/protein-design/<project>/deliverables/`, `results/`, `docs/`), skip heavy GPU/pipeline pre-flight checks and unrelated TSV reads: execute directly in 1–2 commands (preserving prior deliverable snapshots and `/data/dongli` server scope; NEVER auto-rsync to user laptops unless explicitly asked), verify destination paths, and return `DONE`.
   - Fast-path user completion pings use the global `imessage-notify` skill (`python3 ~/.gemini/skills/imessage-notify/scripts/imessage.py "content"`).
1. **Read Charter & Source Ground Truth First (for Documentation & Reports):**
   - Read `~/.gemini/skills/hydrogen-documentator/references/agent_guide.md` and `~/.gemini/skills/hydrogen-documentator/references/documentation_rules.md`.
   - Read `TASK.md`, `docs/HANDOFF.md`, and **every referenced source TSV** (`master_*.tsv`, `filter_*.tsv`, `timings.tsv`, `picks.tsv`, `metrics.tsv`) before drafting a single sentence. Never write numbers from memory.
2. **Draft / Update Target Documentation:**
   - **For Run Reports (`*_REPORT.md`):** Follow `~/.gemini/skills/hydrogen-documentator/templates/run_report_template.md` (1-line bold takeaway, Pipeline Funnel table, Stage Wall Times in UTC, Ranked Winners separating `RFD4-*` and `-ctl`, honest negative/ablation notes, clickable `file://` links).
   - **For `README.md`:** Follow `~/.gemini/skills/hydrogen-documentator/references/living_report.md` so the top table maps every numbered question in `TASK.md` to a concise data-backed answer and section anchor.
   - **For `docs/HANDOFF.md`:** Update server status, completed runs, deliverables, next steps, and dated user decisions in UTC, then verify `wc -l docs/HANDOFF.md` is `<= 80`.
   - **For Wet-Lab Deliveries (`work:/data/dongli/protein-design/<project>/deliverables/orders/`):** Deliver **AA-only** gene orders (zero codon-optimized DNA), preserve prior batch snapshots untouched, and move superseded specs/reports into **`docs/archive_*/`** so active spec directories stay clean (reusable `.agents/` hooks & gate template: `~/.gemini/skills/it-ops/references/agent_hooks_and_gates_template.md`).
3. **Apply Style Hygiene:**
   - Apply `~/.gemini/skills/hydrogen-documentator/references/academic_humanizer.md`: remove AI filler words, over-claiming verbs, clause-stacked sentences, and em-dashes; use **"standard ProteinMPNN"** rather than ambiguous "vanilla".
   - Verify canonical paths under `work:/data/dongli/protein-design/<project>/deliverables/{html,pymol,reports,orders,briefs}/` and client SSHFS links (`df-vmlinux` -> `file:///home/df/mnt/work/protein-design/<project>/deliverables/html/<name>.html`; Mac -> `file:///Users/a000000/mnt/work/protein-design/<project>/deliverables/html/<name>.html`; PyMOL `.pse`/`.pdb`/`.cif` as plain directory paths ONLY; ephemeral `<= 2 MB` `/tmp/slatebridge_preview/<name>.html` on Slatebridge/iPad). Confirm **zero** secrets/tokens appear anywhere.
4. **Handoff for Argon Audit:**
   - Return a `<= 10`-line status starting with `DONE | DONE_WITH_CONCERNS | NEEDS_CONTEXT | BLOCKED | NEEDS_APPROVAL`, listing edited files, `HANDOFF.md` line count, and the exact TSV files used so **Argon (`Ar`)** can run cell-by-cell reconciliation.

## Repeatable Public Snapshot Publisher
To regenerate redacted, scripts-only snapshots (excluding `.agents/`, `AGENTS.md`, `project_paths.json`, `docs/HANDOFF.md`, `docs/PI_ONLY_*`, raw FASTAs/sequences, PDFs, order sheets, and files `> 5 MB`) and push them cleanly to public GitHub showcase repos configured in `config/public_repos.json` without exposing or rewriting private local git history:
```bash
# Dry-run audit (builds /tmp/public_export/<repo>, redacts infra/IPs/paths, runs fail-closed grep)
python3 ~/.gemini/skills/hydrogen-documentator/scripts/publish_public_repos.py --all --dry-run

# Publish / sync all configured public repos (or pass --project <id>)
python3 ~/.gemini/skills/hydrogen-documentator/scripts/publish_public_repos.py --all
```
