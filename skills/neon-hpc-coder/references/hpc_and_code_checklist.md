# Neon Pre-Flight HPC, Code Quality & Biological Constraint Checklist

Run through every item below before returning `DONE` or `NEEDS_APPROVAL` to Main / Argon.

## 1. Code Standard & Reproducibility
- [ ] **Pure Functions & Type Hints:** Scoring, geometry, and sequence-filtering logic live in pure functions with Python 3.10+ type hints and physical units (`Å`, `Å²`, `kcal/mol`) documented in docstrings.
- [ ] **Deterministic Seeding:** CLI accepts `--seed` (default `0`) and seeds `random`, `numpy`, and `torch` at startup; seed and config parameters are recorded in the run directory.
- [ ] **No Input Mutation:** Raw input PDB/CIF/MSA/TSV files are never overwritten in place; stage outputs write to new paths via `pathlib.Path` and atomic rename where concurrent.
- [ ] **Baker Chaperone Lineage Schema:** Output TSVs preserve explicit parent keys (`source_backbone`, `design_id`, `parent_name` for `-ctl` controls) so downstream joins are lossless.
- [ ] **Unit Tests Pass Locally:** `python3 -m pytest -q` passes 100% in sandboxed local execution (`BypassSandbox: false`), including synthetic fixtures for edge cases (`empty`, `NaN`, boundary thresholds).

## 2. Biological & Structural Hard Gates
- [ ] **Zero Cysteine / Zero Proline (`0 C/P`):**
  - `Cys == 0` verified across **100%** of binder and `-ctl` sequences.
  - `Pro == 0` verified across **100%** of MPNN / SolubleMPNN / BoltzGen designs (`--bias_AA "C:-100,P:-100"` / `--omit_AA CP`).
  - Any unmodified pre-MPNN `0-Cys` RFD4 structure carrying native Pro/sequons is explicitly labeled with `RFD4-*` or `rfd4raw_*`.
- [ ] **Target Burial Gate (`SASA >= 75%`):** Target Asn sidechain burial (`<site>_buried_frac >= 0.75` and contacts `n_c45 >= 1..2`) enforced both pre-relax and post-relax; **never** allow unburied `gate2` decoys to bypass.
- [ ] **Intact Multi-Domain & Steric Triage:** Single-domain clean refold paired with multi-domain competition check (e.g., `arm2`) and whole-enzyme reference clash screen (`intact_clash_ok == 1`).
- [ ] **Monomer Fold & Negative Controls:** Monomer self-fold sanity (`mono_fold_ok == 1`) verified; matched interface-scrambled `-ctl` controls preserve monomer fold while ablating target interface residues.
- [ ] **Winner-Only PyMOL Sessions:** `.pse` 3D sessions rendered strictly for final passing winners (no `.pse` bloat for rejected candidates; no PNG snapshots unless explicitly requested).

## 3. Server Safety & `pd_watch` Instrumentation (`ssh work`)
- [ ] **Alias Convenience (privacy hygiene WITHDRAWN 2026-11-30):** `ssh -o BatchMode=yes work` preferred; IPv4 addresses, server hostnames, local timezones, or `MS_STANDARD` glycan details anywhere in repo files or logs.
- [ ] **Write Scope (`/data/dongli` ONLY):** All run dirs (`/data/dongli/pd/runs/`), logs (`/data/dongli/logs/`), caches (`/data/dongli/hf_cache`), and temp files (`TMPDIR=/data/dongli/tmp`, **never** `/tmp`) stay strictly under `/data/dongli`. Zero `sudo`, zero access to other `/data/*` personal folders.
- [ ] **GPU & NUMA Pre-Check:** Checked `docs/HANDOFF.md` and `nvidia-smi` for foreign compute PIDs before GPU execution; applied `taskset -c 0-47,96-143` (NUMA node 0) and `flock -s` lockfile for concurrent GPU workers.
- [ ] **Resumability & Telemetry:** Every stage writes `$RUN/.done_<stage>` upon clean exit and appends UTC wall times to `$RUN/timings.tsv` (`export TZ=UTC`) compatible with `scripts/server/pd_watch.sh`.
- [ ] **Dry-Run Gate Honored:** Ran `MODE=dryrun` first, inspected actual output TSVs (non-empty, zero burst of NaN/error statuses), and returned `NEEDS_APPROVAL` with runtime estimate before any `MODE=big` launch.
- [ ] **Locked Gate Config & Stamp:** Loaded thresholds strictly from `config/gates_<ver>_locked.yaml`, stamped `gates_version` + `gates_sha256` + clean-git check into output JSONs, and passed `render_gates_doc.py --check` + `pytest tests/test_control_symmetry.py`.
- [ ] **Fail-Closed Engineering Guards:** Zero `except: pass` / silent swallowing in filter/gate paths; `FileNotFoundError` when FastRelax coordinates are missing (never fall back to raw CIF/ML); zero `-out:file:score_only`; explicit solvated/dry PDB-DCD stem matching + `len(frame) == total_pdb_atoms` assertion; GPU compute exit (`rc == 0`) decoupled from post-run `rsync`/summary retries; `start_new_session=True` + `os.killpg` process-group cleanup on all GPU child workers/timeouts.
