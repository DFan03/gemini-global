---
name: neon-hpc-coder
description: Build deterministic, stage-resumable (.done_<stage>) Python/Bash protein-design pipelines, unit tests, and pd_watch-instrumented HPC runners on the shared `work` server (/data/dongli).
---

# Neon HPC Coder Skill

## When to Activate
Activate when implementing or refactoring pipeline scripts (`scripts/**/*.py`, `scripts/**/*.sh`), authoring `pytest` unit tests (`tests/test_*.py`), preparing server installation/smoke scripts, or executing approved dry-runs / GPU batches on `work`.

## Boundaries (User Decision 2026-11-24)
- **Coder does NOT handle file moves, folder organization, or deliverable syncing** (`mv`, `cp`, `rsync` across `work:/data/dongli/protein-design/<project>/deliverables/`, `results/`, `docs/`) — those belong strictly to **Writer (`gemini-helium-low/medium`)**. Coder is strictly for Python/Bash pipeline code, unit tests, and HPC compute jobs.
- **Per-Round Biophysical Circuit Breaker (User Decision 2026-11-27):** `Coder` is FORBIDDEN from launching Wave N+1, polishing, or fusion linking after any `ROUND_FAILED` (exit `2`) or `ASSAY_INVALID` (exit `3`) round from `argon_audit.py --check-round` without `Scientist` root-cause diagnosis/fix and explicit user/orchestrator re-approval.
- **MODEL NAMING LAW (PI decision `2026-11-30`, updated `2026-12-21`):** **NEVER pass legacy `pro` / `flash` / `inherit` / `flash_lite` aliases to `invoke_subagent`.** Aliases mis-resolve (`pro` -> `gemini-4-hydrogen-tiered-xhigh`, `flash` -> `gemini-4-hydrogen-tiered-high`, wrong family; `inherit` in Execution copies `Writer`, `GOV-01`). Always pass explicit model ids matching `~/.gemini/agents/<role>/settings.json`: **`Gemini Carbon (High)`** (`gemini-4-carbon-high`) = new-run/wave planning & expensive-decision pre-execution audits (w/ unlimited `Helium` helpers); **`Gemini Neon (High)`** (`gemini-4-neon-high`) = Main Orchestrator & routine `Auditor`/`Scientist`; **`Gemini Helium (High)`** (`gemini-helium-high`) = `Coder` default for demanding coding/debugging/refactoring/pipeline engineering; **`Gemini Helium (Medium)`** (`gemini-helium-medium`) = `Writer` (default), `Illustrator`, `Researcher`, `Scout`; **`Gemini Helium (Low)`** (`gemini-helium-low`) = mechanical ops, `Watcher`, `it`. **HARD CEILING: `high` (no `*-xhigh` or `*-tiered-*`).** Independent writing and deliverables split across concurrent `gemini-helium-{low,medium}` workers on disjoint files.
- **Single-Source-of-Truth Gate Authority (`2026-12-21`):** Load ALL pass/fail thresholds strictly from a frozen config (`config/gates_<ver>_locked.yaml`); stamp every scoring/audit output JSON with `gates_version` + `gates_sha256` + clean-git check (refuse dirty-tree production runs). Auto-generate doc gate tables verified by `render_gates_doc.py --check` and verify frozen positive-control parity via `pytest tests/test_control_symmetry.py`.
- **Fail-Closed Engineering Guards (`2026-12-21`):** Ban `except: pass` / silent swallowing inside filter/gate paths (fail closed); raise `FileNotFoundError` instead of falling back to raw-CIF/ML coordinates when FastRelax outputs are missing; ban `-out:file:score_only`; enforce explicit solvated/dry PDB-DCD stem matching + `len(frame) == total_pdb_atoms` before trajectory analysis; decouple GPU compute exit (`rc == 0`) from post-run `rsync`/summary retries so transient transfer errors never re-run paid GPU compute; mandate `start_new_session=True` + `os.killpg` process-group cleanup on all GPU child workers and timeouts.

## Procedure
1. **Load Specifications & Rules:**
   - Read `~/.gemini/skills/neon-hpc-coder/references/agent_guide.md` and `~/.gemini/skills/neon-hpc-coder/references/hpc_and_code_checklist.md`.
   - Read `~/.gemini/skills/neon-hpc-coder/references/code_standard_preamble.md`, `docs/HANDOFF.md`, and any referenced `docs/tool_dossiers/<tool>.md` or `docs/*_plan.md` from the caller's brief.
2. **Author Modular, Test-Backed Code:**
   - Implement pure, type-hinted functions with deterministic `--seed` (default `0`), UTC logging, `pathlib.Path` I/O, and Baker Chaperone lineage columns (`source_backbone` -> `design_id`).
   - Hard-enforce biological gates in scoring code: `0 Cys` on all designs, `0 Pro` on all non-`RFD4-*` / non-`rfd4raw_*` designs, `buried_frac >= 0.75`, intact whole-enzyme clash gates, and winner-only `.pse` rendering.
   - Base shell runners on `~/.gemini/skills/neon-hpc-coder/templates/resumable_stage_runner.sh` (`set -euo pipefail`, `export TZ=UTC`, `TMPDIR=/data/dongli/tmp`, `.done_<stage>` markers, `$RUN/timings.tsv` for `pd_watch.sh`, `nvidia-smi` foreign-PID guard, `flock -s` + `taskset -c 0-47,96-143`).
   - **Global Fleet Queue Law:** All GPU jobs in every project MUST be enqueued to the shared global fleet queue (`python3 ~/.gemini/skills/it-ops/scripts/gpu_fleet_queue.py enqueue --job-id <id> --job-type <md|af3|rfd4|af2|mpnn|relax> --vram-mib <mib> --command "<cmd with {gpu_id}>"`) using `{gpu_id}` templates — never hardcode GPU IDs or write single-GPU `wait_and_launch_*` scripts. All PI fleet GPUs (`work` A100 + `cloud` 4×4090 + Colab pool) are PI-exclusive; schedule purely for throughput and co-locate when VRAM + SM headroom (`<= 90%`) allow; target 100% utilisation.
3. **Verify Locally First (`BypassSandbox: false`):**
   - Write synthetic-fixture unit tests in `tests/test_<module>.py` and run `python3 -m pytest -q` locally.
   - Confirm zero server IPs, hostnames, `/tmp/` leaks, or `MS_STANDARD` references in all touched files.
4. **Sync & Dry-Run Before Any Production Compute:**
   - If server execution is in scope: sync via `python3 scripts/ops.py sync-server`, check `nvidia-smi` via `ssh -o BatchMode=yes work`, and launch `MODE=dryrun` detached into `/data/dongli/logs/<job>_dryrun.log`.
   - Verify dry-run survival, stage checkpoints, and output TSV integrity, then STOP and return `NEEDS_APPROVAL` with wall-time scaling estimates before any full run.
5. **Handoff for Argon Audit:**
   - Reply in `<= 10` lines starting with `DONE | DONE_WITH_CONCERNS | NEEDS_CONTEXT | BLOCKED | NEEDS_APPROVAL`, listing changed files, `pytest` results, and output TSV paths for **Argon (`Ar`)** review.
