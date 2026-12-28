# Reusable Global `.agents/` Hooks & Locked-Gate Template

Standard, target-agnostic control-plane governance template for every protein-design project (`<project_root>/` on `prd-ai`, heavy data & `deliverables/` on `work`).

## 1. Standard Nested `PreToolUse` `hooks.json` Schema

Place at `<project_root>/.agents/hooks.json`:

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": ".*",
        "hooks": [
          {
            "type": "command",
            "command": "python3 .agents/scripts/session_cap.py"
          },
          {
            "type": "command",
            "command": "python3 .agents/scripts/ops_nudge.py"
          }
        ]
      }
    ],
    "PostCompact": [
      {
        "matcher": ".*",
        "hooks": [
          {
            "type": "command",
            "command": "python3 .agents/scripts/post_compact_guard.py"
          }
        ]
      }
    ]
  }
}
```

> **Note:** Check exact hook event names supported by your installed `agy` CLI version (`PreToolUse`, `Stop`, `PostCompact`). Keep every hook script fast (`< 50 ms`), stdlib-only, and fail-safe on malformed stdin.

## 2. Stat-Cached `session_cap.py` (`200k` / `260k` + `180k` Main Soft Notice)

Mechanically prevents `O(K²)` context-cost explosions without locking out coordination:

| Role | Token Threshold | Action |
|---|---|---|
| **Main Orchestrator** | `180,000` (`180k`) | Advisory `allow` + soft `COMPACT NOW` notice (NEVER lock out Main) |
| **Routine Workers** (`Coder`, `Writer`, `Illustrator`, `Researcher`, `Scout`, `Watcher`, `it`) | `200,000` (`200k`) | Hard `PreToolUse` `deny` (write handoff, commit, respawn fresh) |
| **High-Tier Auditors / Scientists** (`gemini-4-neon-high`, `gemini-4-carbon-high`) | `260,000` (`260k`) | Hard `PreToolUse` `deny` (post verdict, kill & respawn fresh if needed) |

Implementation rules:
- **Stat cache:** Cache `(transcript_path, st_mtime_ns, st_size) -> last_context_tokens` in a small local JSON file so repeated tool calls skip re-parsing `transcript.jsonl`.
- **Deadlock-free whitelist:** Always `allow` `read_board` (plus any lightweight checkpoint/handoff write explicitly required to exit) so agents can read stop/handover directives even when near or over the cap.
- **Zero workaround policy:** When denied, persist state to disk / `docs/HANDOFF.md`, commit locally, and let a fresh session continue.

## 3. Clean `post_compact_guard.py` (`runs/resume_state.json`)

Maintains a compact machine-readable anchor surviving `/compact` and session restarts:
- Read `<project_root>/runs/resume_state.json` containing: active wave ID, live PIDs/log paths, locked gate file + SHA256, `ORDER-LOCKED` vs `IN-PIPELINE` counts, and pending next action.
- Print a concise reminder (`<= 15` lines) pointing to `AGENTS.md`, `docs/HANDOFF.md`, and `runs/resume_state.json` so resumed context re-anchors against ground truth instead of stale chat memory.

## 4. Two-Plane `ops_nudge.py`

Enforces the Two-Plane & Two-Audience File-Routing Law mechanically:
- **Control plane (`prd-ai:/home/prd/protein-design/<project>/`):** ONLY `AGENTS.md`, `.git/`, `.agents/`, `docs/HANDOFF.md`, `scripts/`, `tests/`, `project_paths.json`, and tiny state JSONs.
- **Human deliverables plane (`work:/data/dongli/protein-design/<project>/deliverables/`):** `{html,pymol,reports,orders,briefs}/` (never scattered into `docs/`, `results/`, or `prd-ai`; ephemeral `<= 2 MB` `/tmp/slatebridge_preview/<name>.html` allowed strictly for iPad/Slatebridge previews).
- **Script-first nudge:** Advise twice on hand-rolled `rsync`/`scp`/`tar` delivery sequences, then deny and point to `python3 scripts/ops.py` (`checkpoint`, `sync-server`, `fetch`, `status`). Also warn on sustained compute invocations attempted directly on `prd-ai` login node.

## 5. Single-Source-of-Truth Locked Gate Config & Parity Tests

Every active project separates thresholds from code and prose:
1. **`config/gates_<ver>_locked.yaml`** — sole authoritative threshold file (`gates_version`, `status`, all stage cutoffs).
2. **`scripts/render_gates_doc.py --check`** — auto-generates the locked gate Markdown table inside `AGENTS.md` between marker comments (`<!-- GATES_TABLE_START -->` / `<!-- GATES_TABLE_END -->`) and exits non-zero on drift (zero manual edits).
3. **`gates_version` + `gates_sha256` + clean-git stamp** — every scoring and audit output JSON stamps the loaded YAML version, SHA256 prefix, and git clean/dirty state; production runs refuse dirty working trees.
4. **`pytest tests/test_control_symmetry.py`** — asserts every frozen positive control passes every active hard gate loaded directly from `config/gates_<ver>_locked.yaml`.

## 6. `docs/archive_*/` Hygiene

- Keep active spec directories clean: whenever a plan, audit, or gate version is superseded, move historical Markdown/TSV files into `docs/archive_<tag>_<YYYY-MM>/` rather than leaving them beside active specs.
- Keep `AGENTS.md` Active References clearly separating active specs from superseded archives (`do NOT cite as active`).
- Keep `docs/HANDOFF.md` strictly `<= 80` lines in UTC (verified via `check_handoff_budget.py`).

## 7. Zero-Setup Global GPU Queue (Every New Project)

New projects need **zero** per-project GPU scheduler/watchdog/Colab setup — global `gpu-fleet-watchdog.service`, `gpu-fleet-dispatcher.service`, and `gpu-fleet-colab-pool.service` auto-detect the project from CWD under `~/protein-design/<project>`:
- Enqueue all GPU jobs to `~/.gemini/state/gpu_queue/`:
  ```bash
  python3 ~/.gemini/skills/it-ops/scripts/gpu_fleet_queue.py enqueue --job-id <id> --job-type <md|af3|rfd4|af2|mpnn|relax> --vram-mib <mib> --command "<cmd with {gpu_id}>"
  ```
- Never hardcode GPU IDs (`CUDA_VISIBLE_DEVICES=0`, `--assert-gpu-id 1`) or write single-GPU `wait_and_launch_*` scripts; co-locate cleanly (`<= 90%` SM util + VRAM margin) across all PI-exclusive GPUs (`work` A100 + `cloud` 4×4090 + Colab `G4`/`A100`/`L4`, never `T4`/`H100`).
