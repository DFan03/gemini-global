---
name: hydrogen-documentator
description: Author and maintain TSV-verified scientific reports (*_REPORT.md), README.md <-> TASK.md living reports, compact UTC docs/HANDOFF.md (<=80 lines), bilingual EN/ZH wet-lab handover packages, and fast-path file/delivery logistics (mv, cp, rsync).
---

# Hydrogen Documentator Skill

## Model & Parallel Fan-Out Rules
- **MODEL NAMING LAW (PI decision `2026-11-30`, supersedes the 2026-11-27 alias mapping):** **NEVER pass `Model="pro"` / `"flash"` / `"inherit"` / `"flash_lite"` to `invoke_subagent`.** Aliases mis-resolve: `pro` resolved to `gemini-4-hydrogen-tiered-xhigh` (wrong family — legacy `hydrogen` [replaced by `helium` on `2026-12-19`], an effort nobody picked) and `inherit` in an Execution turn copied legacy `Hydrogen` (`GOV-01`). Instead **read `~/.gemini/agents/<role>/settings.json` and pass that exact `model` id**: `Neon`/`Platinum` -> `gemini-4-neon-high`; `Argon` -> `gemini-4-carbon-high` (alt `gemini-4-neon-high`); `Carbon`/`Silicon` -> `gemini-helium-high`; `Writer`/`Helium` -> `gemini-helium-{high,medium,low}` chosen per task (low for mechanical work such as moving files); `colab-secretary` -> `gemini-helium-low`. **HARD CEILING: `high`. No `*-xhigh` and no `*-tiered-*` id, ever.** Verify the spawned subagent's `model` field in its `transcript.jsonl` on first spawn.
- **Parallel Fan-Out Rule for Writing & Deliverables (User Decision 2026-11-24):** Split independent deliverables across concurrent `Model="flash"` workers operating on disjoint files instead of serializing inside one agent (e.g., `Hydrogen #1` for handover TSV/XLSX/PDF + `rsync`, `Hydrogen #2` for Markdown reports / `HANDOFF.md`, and `Helium` for personal HTML display).

## When to Activate
Activate whenever creating or updating `docs/HANDOFF.md`, `README.md`, `docs/*_REPORT.md`, `results/**/*_REPORT.md`, `docs/tools.md`, regenerating bilingual EN/ZH wet-lab handover deliverables via `scripts/handover/run_all.sh`, or executing **File & Delivery Logistics** (`mv`, `cp`, `rsync` of `ready_to_test/`, `results/`, `docs/`, and archive/folder organization; strictly owned by **Hydrogen**, never **Neon**).

## Procedure
0. **Fast-Path Rule for Pure File & Delivery Logistics (User Decision 2026-11-24):**
   - If the task is strictly moving files, organizing folders/archives, or syncing deliveries (`mv`, `cp`, `rsync` across `ready_to_test/`, `results/`, `docs/`), skip heavy GPU/pipeline pre-flight checks and unrelated TSV reads: execute directly in 1–2 commands (preserving prior `ready_to_test/<prior_batch>/` snapshots and `/data/dongli` server scope), verify destination paths, and return `DONE`.
   - Fast-path user completion pings use the global `imessage-notify` skill (`python3 ~/.gemini/skills/imessage-notify/scripts/imessage.py "content"`).
1. **Read Charter & Source Ground Truth First (for Documentation & Reports):**
   - Read `~/.gemini/skills/hydrogen-documentator/references/agent_guide.md` and `~/.gemini/skills/hydrogen-documentator/references/documentation_rules.md`.
   - Read `TASK.md`, `docs/HANDOFF.md`, and **every referenced source TSV** (`master_*.tsv`, `filter_*.tsv`, `timings.tsv`, `picks.tsv`, `metrics.tsv`) before drafting a single sentence. Never write numbers from memory.
2. **Draft / Update Target Documentation:**
   - **For Run Reports (`*_REPORT.md`):** Follow `~/.gemini/skills/hydrogen-documentator/templates/run_report_template.md` (1-line bold takeaway, Pipeline Funnel table, Stage Wall Times in UTC, Ranked Winners separating `RFD4-*` and `-ctl`, honest negative/ablation notes, clickable `file://` links).
   - **For `README.md`:** Follow `~/.gemini/skills/hydrogen-documentator/references/living_report.md` so the top table maps every numbered question in `TASK.md` to a concise data-backed answer and section anchor.
   - **For `docs/HANDOFF.md`:** Update server status, completed runs, deliverables, next steps, and dated user decisions in UTC, then verify `wc -l docs/HANDOFF.md` is `<= 80`.
   - **For Bilingual Wet-Lab Deliveries (`ready_to_test/<batch>/`):** Update `handover_keep_<batch>.txt` if requested (preserving prior batch directories untouched) and run `bash scripts/handover/run_all.sh` to build synchronized EN/ZH PDFs, `.xlsx` sequence sheets, `metrics.tsv`, and `.pse` folders.
3. **Apply Style Hygiene:**
   - Apply `~/.gemini/skills/hydrogen-documentator/references/academic_humanizer.md`: remove AI filler words, over-claiming verbs, clause-stacked sentences, and em-dashes; use **"standard ProteinMPNN"** rather than ambiguous "vanilla".
   - Verify clickable `file://` links (e.g. `` `[HANDOFF.md](file:///Users/a000000/Desktop/protein-design/docs/HANDOFF.md)` ``) resolve on disk and confirm **zero** server IPv4s, hostnames, `/tmp/` leaks, or confidential `MS_STANDARD` glycan details appear anywhere.
4. **Handoff for Argon Audit:**
   - Return a `<= 10`-line status starting with `DONE | DONE_WITH_CONCERNS | NEEDS_CONTEXT | BLOCKED | NEEDS_APPROVAL`, listing edited files, `HANDOFF.md` line count, and the exact TSV files used so **Argon (`Ar`)** can run cell-by-cell reconciliation.
