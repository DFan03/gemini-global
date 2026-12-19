---
name: neon-hpc-coder
description: Build deterministic, stage-resumable (.done_<stage>) Python/Bash protein-design pipelines, unit tests, and pd_watch-instrumented HPC runners on the shared `work` server (/data/dongli).
---

# Neon HPC Coder Skill

## When to Activate
Activate when implementing or refactoring pipeline scripts (`scripts/**/*.py`, `scripts/**/*.sh`), authoring `pytest` unit tests (`tests/test_*.py`), preparing server installation/smoke scripts, or executing approved dry-runs / GPU batches on `work`.

## Boundaries (User Decision 2026-11-24)
- **Neon does NOT handle file moves, folder organization, or `ready_to_test/` delivery syncing** (`mv`, `cp`, `rsync` across `ready_to_test/`, `results/`, `docs/`) — those belong strictly to **Hydrogen (`H`)**. Neon is strictly for Python/Bash pipeline code, unit tests, and HPC compute jobs.
- **Per-Round Biophysical Circuit Breaker (User Decision 2026-11-27):** `Neon` is FORBIDDEN from launching Wave N+1, polishing, or fusion linking after any `ROUND_FAILED` (exit `2`) or `ASSAY_INVALID` (exit `3`) round from `argon_audit.py --check-round` without `Platinum` root-cause diagnosis/fix and explicit user/orchestrator re-approval.
- **MODEL NAMING LAW (PI decision `2026-11-30`, supersedes the 2026-11-27 alias mapping):** **NEVER pass `Model="pro"` / `"flash"` / `"inherit"` / `"flash_lite"` to `invoke_subagent`.** Aliases mis-resolve: `pro` resolved to `gemini-4-hydrogen-tiered-xhigh` (wrong family — legacy `hydrogen` [replaced by `helium` on `2026-12-19`], an effort nobody picked) and `inherit` in an Execution turn copied legacy `Hydrogen` (`GOV-01`). Instead **read `~/.gemini/agents/<role>/settings.json` and pass that exact `model` id**: `Neon`/`Platinum` -> `gemini-4-neon-high`; `Argon` -> `gemini-4-carbon-high` (alt `gemini-4-neon-high`); `Carbon`/`Silicon` -> `gemini-helium-high`; `Writer`/`Helium` -> `gemini-helium-{high,medium,low}` chosen per task (low for mechanical work such as moving files); `colab-secretary` -> `gemini-helium-low`. **HARD CEILING: `high`. No `*-xhigh` and no `*-tiered-*` id, ever.** Verify the spawned subagent's `model` field in its `transcript.jsonl` on first spawn. Independent writing and deliverables split across concurrent `gemini-helium-*` workers on disjoint files (e.g. `Hydrogen #1` for handover TSV/XLSX/PDF + delivery, `Hydrogen #2` for Markdown reports / `HANDOFF.md`, `Helium` for HTML display) rather than serializing inside one agent.

## Procedure
1. **Load Specifications & Rules:**
   - Read `~/.gemini/skills/neon-hpc-coder/references/agent_guide.md` and `~/.gemini/skills/neon-hpc-coder/references/hpc_and_code_checklist.md`.
   - Read `~/.gemini/skills/neon-hpc-coder/references/code_standard_preamble.md`, `docs/HANDOFF.md`, and any referenced `docs/tool_dossiers/<tool>.md` or `docs/*_plan.md` from the caller's brief.
2. **Author Modular, Test-Backed Code:**
   - Implement pure, type-hinted functions with deterministic `--seed` (default `0`), UTC logging, `pathlib.Path` I/O, and Baker Chaperone lineage columns (`source_backbone` -> `design_id`).
   - Hard-enforce biological gates in scoring code: `0 Cys` on all designs, `0 Pro` on all non-`RFD4-*` / non-`rfd4raw_*` designs, `buried_frac >= 0.75`, intact whole-enzyme clash gates, and winner-only `.pse` rendering.
   - Base shell runners on `~/.gemini/skills/neon-hpc-coder/templates/resumable_stage_runner.sh` (`set -euo pipefail`, `export TZ=UTC`, `TMPDIR=/data/dongli/tmp`, `.done_<stage>` markers, `$RUN/timings.tsv` for `pd_watch.sh`, `nvidia-smi` foreign-PID guard, `flock -s` + `taskset -c 0-47,96-143`).
3. **Verify Locally First (`BypassSandbox: false`):**
   - Write synthetic-fixture unit tests in `tests/test_<module>.py` and run `python3 -m pytest -q` locally.
   - Confirm zero server IPs, hostnames, `/tmp/` leaks, or `MS_STANDARD` references in all touched files.
4. **Sync & Dry-Run Before Any Production Compute:**
   - If server execution is in scope: sync via `scripts/sync_to_server.sh`, check `nvidia-smi` via `ssh -o BatchMode=yes work`, and launch `MODE=dryrun` detached into `/data/dongli/logs/<job>_dryrun.log`.
   - Verify dry-run survival, stage checkpoints, and output TSV integrity, then STOP and return `NEEDS_APPROVAL` with wall-time scaling estimates before any full run.
5. **Handoff for Argon Audit:**
   - Reply in `<= 10` lines starting with `DONE | DONE_WITH_CONCERNS | NEEDS_CONTEXT | BLOCKED | NEEDS_APPROVAL`, listing changed files, `pytest` results, and output TSV paths for **Argon (`Ar`)** review.
