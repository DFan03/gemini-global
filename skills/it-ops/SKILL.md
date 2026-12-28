---
name: it-ops
description: >-
  Global 3-layer zero-token IT/compute operations supervisor (`it`, gemini-helium-low)
  and universal blocking fleet watchdog (`fleet_watchdog.py`) covering systemd user services,
  multi-hop SSH GPU nodes, Colab pools/queues, and log stall detection.
---

# Global 3-Layer IT / Compute Operations (`it-ops`)

Universal, project-agnostic fleet monitoring and self-healing across `systemd --user` daemons, remote GPU hosts (`ssh` / nested jump), Colab pools, and queue directories.

## Architecture
1. **Layer 1 — Autonomous Services + Global Zero-Setup Config (`config/fleet_config.json`):**
   - Global `gpu-fleet-watchdog.service`, `gpu-fleet-dispatcher.service`, and `gpu-fleet-colab-pool.service` operate under `systemd --user` (`Restart=always`, `RestartSec=10`) with **zero per-project setup required** (projects under `~/protein-design/<project>` are auto-detected from CWD; optional `runs/fleet_registry.json` overlays are auto-discovered).
2. **Layer 2 — Zero-Token Blocking Watchdog (`scripts/fleet_watchdog.py` + `scripts/run_fleet_watchdog_daemon.py`):**
   - Runs as a non-daemon background task (`run_command`, `WaitMsBeforeAsync=500`, `IsDaemon=False`):
     ```bash
     python3 ~/.gemini/skills/it-ops/scripts/fleet_watchdog.py --registry ~/.gemini/state/merged_fleet_registry.json --poll-s 60 --heartbeat-s 3600
     ```
   - Consumes `0` LLM tokens while polling; exits `0` with compact JSON only on a real event, hourly `HEARTBEAT`, or `--once`.
3. **Layer 3 — Swarm Supervisor (`~/.gemini/agents/it/`):**
   - Coordinators spawn `it` on the swarm board:
     ```text
     swarm{action:"add", name:"it", model:"gemini-helium-low", workspace:"inherit", brief:"..."}
     ```
   - `it` may auto-restart crashed services marked `"auto_restart": true`, verifies health, posts `<= 5`-line alerts to `@coordinator` (and for `IDLE_PAID_GPU`, `GPU_IDLE_WITH_WORK`, or `FREE_GPU_DETECTED`, ALWAYS tags BOTH `@coordinator` AND the active GPU coder directly), and immediately re-arms `fleet_watchdog.py`. It never edits pipeline code, never kills or renices running jobs, and schedules across all PI-exclusive GPUs (preferring idle GPUs first, then co-locating when VRAM and SM headroom allow).

## `fleet_registry.json` Schema
```json
{
  "systemd_services": [
    {"unit": "my-pool.service", "auto_restart": true, "crash_loop_restarts": 3}
  ],
  "hosts": {
    "work": {"authorized_gpus": [0], "idle_util_pct": 5, "idle_s": 600},
    "cloud": {
      "ssh_target": "cloud",
      "authorized_gpus": [0, 1, 2, 3],
      "allow_coexist": true,
      "coexist_max_util_pct": 90,
      "coexist_safety_margin_mib": 1500,
      "idle_util_pct": 5,
      "idle_s": 120,
      "free_mem_mib": 18000
    }
  },
  "colab_pool": {
    "pool_status_path": "/home/prd/.gemini/state/colab_pool/pool_status.json",
    "queue_dir": "/home/prd/.gemini/state/colab_queue",
    "queue_low_threshold": 2
  },
  "watch_logs": [
    {"name": "worker_log", "host": "local", "path": "/path/to/worker.log", "service": "my-pool.service", "stall_s": 600}
  ]
}
```

## CLI Flags (`fleet_watchdog.py`)
- `--registry <path>`: Path to `fleet_registry.json` (required).
- `--poll-s <int>`: Poll interval in seconds (default `60`).
- `--stall-s <float>`: Default log mtime stall threshold in seconds (default `600`).
- `--idle-s <float>`: Default GPU idle threshold in seconds (default `600`).
- `--heartbeat-s <float>`: Quiet heartbeat interval in seconds (`0` disables; default `3600`).
- `--state-file <path>`: Atomic JSON state file path (default: `.fleet_watchdog_state.json` beside registry).
- `--once`: Run one probe cycle, print compact JSON, and exit `0`.

## Event Payload Schema
`fleet_watchdog.py` prints a single JSON object to stdout on exit:
- `timestamp`: UTC ISO-8601 timestamp (`YYYY-MM-DDTHH:MM:SSZ`).
- `trigger`: `"EVENT"` | `"HEARTBEAT"` | `"ONCE"`.
- `events`: List of event objects with `"type"` in:
  - `SERVICE_DOWN` (`unit`, `reason`, `auto_restart`, `active_state`, `sub_state`, `main_pid`, `n_restarts`)
  - `GPU_IDLE_WITH_WORK` (`host`, `gpu`, `util_pct`, `mem_mib`, `idle_for_s`, `pending`)
  - `FREE_GPU_DETECTED` (`host`, `gpu`, `mem_mib`, `util_pct`, `pids_count`)
  - `JOB_STALLED` (`name`, `host`, `path`, `age_s`, `stall_s`)
  - `COLAB_FAILED` (`prev_failed`, `failed`, `delta`)
  - `COLAB_DROPPED` (`prev_active_slots`, `active_slots`, `dropped`, `pending`)
  - `QUEUE_LOW` (`pending`, `running`, `threshold`)
  - `QUEUE_DRAINED` (`done`, `failed`)
  - `PROBE_ERROR` (`host`, `detail`)
  - `HEARTBEAT` (`elapsed_s`)
- `services`, `hosts`, `colab_pool`, `logs`: Compact current snapshot for context.

## Ephemeral Burst-Node & Cross-Node Portability Law

All compute nodes (`work`, `cloud`, and temporary paid burst nodes) share one canonical path contract ([`references/node_path_contract.md`](references/node_path_contract.md)): `/data/miniforge3/envs/{mtgase_md,af3,rfd4,mpnn}`, `/data/tools/{alphafold3,rfd4_proteina,LigandMPNN,ProteinMPNN}`, `/data/weights/{af3,mpnn}`, and `/data/cache/hf` with mandatory compatibility symlink `/data/dongli/hf_cache -> /data/cache/hf`.

1. **Pre-Allocation Gate:** All run scripts, configs, and manifests MUST be Gate-1/2 `ACCEPTED` *before* the PI allocates paid burst GPUs.
   - **HARD RULE (PI Decision `2026-12-22`) — Pre-Compute ALL GPU-Independent CPU Work BEFORE Renting Burst GPUs:**
     - **NEVER** give the green light to rent a paid burst GPU server (`cloud2`, etc.) until **ALL GPU-independent CPU prep tasks** (e.g., Step-1 Rosetta FastRelax, `PROPKA3`, backbone filtering, input manifest/JSON generation, and a ready backlog of pure-GPU AF3/MD inputs) are **already completed on free local CPUs (`work`, 192 cores) AND pre-staged on `cloud1`**.
     - Pre-Allocation Audits MUST **BLOCK** burst rental if GPU-independent CPU prep is not already pre-computed and staged on `cloud1` ready for Minute-0 pure-GPU execution. Never run heavy CPU prep on a rented GPU server while paid GPUs sit idle.
2. **One-Command Bootstrap (`scripts/bootstrap_burst_node.py`):** Provisions `prd-ai` + `work` keys & SSH configs (`IdentitiesOnly yes`, `ConnectTimeout 15`, `ServerAliveInterval 30`, `sshd MaxStartups 100:30:200`), mounts `/data` on the largest disk with `/data/dongli/hf_cache -> /data/cache/hf`, streams staged waves over same-provider private LAN (`tar -chf - | zstd -T4 -1`, dereferencing HF/Xet symlinks with `-h`/`-L`), enforces `0` broken symlinks (`find -xtype l`), runs GPU/stack checks + live 1-file `rsync` (`work <- burst`), and registers the node in `fleet_registry.json`.
   ```bash
   python3 ~/.gemini/skills/it-ops/scripts/bootstrap_burst_node.py \
     --alias <alias> --hostname <ip> --port <port> --user <user> \
     --seed-host cloud --work-host work --registry runs/fleet_registry.json
   ```
3. **Preemptible Zero-Idle Backfill:** Start pre-audited MD/compute jobs the second `Wave-1` (`mtgase_md`) completes while `Wave-2A/2B` stream; treat preemptible/spot GPUs as zero-idle backfill (checkpoint/resume atomically per job via `.claim_`/`.done_` sentinels, peel off GPUs only for pre-audited jobs, and immediately drain/handoff on preemption without losing state).
   - **Preemptible Zero-Idle Backfill Law:** NEVER leave paid burst GPUs idle during script edits, audits, or smoke-test waits — immediately backfill idle GPUs with pre-audited MD or generation work and preempt/takeover only when the new run is ready.
   - **Queue Depth `>= +2` Law (`+1` = Red Light):** Every active GPU pool MUST hold `>= 2` queued ready waves/jobs ahead of the running job; hitting `+1` is already a RED LIGHT requiring immediate refill (never wait until `0`).
4. **Safe Teardown & Alert (`scripts/release_burst_node.py`):** Verifies `0` active GPU jobs on `<alias>`, stops specified local `systemd --user` burst units, removes `<alias>` from `fleet_registry.json`, and fires a visible desktop release alert (`--display-host`).
   ```bash
   python3 ~/.gemini/skills/it-ops/scripts/release_burst_node.py \
     --alias <alias> --registry runs/fleet_registry.json --units <unit1,unit2>
   ```

## Fail-Closed GPU Worker & Process-Group Guards (`2026-12-21`)
- **Process-Group Cleanup:** Launch every GPU child worker with `start_new_session=True` and terminate via `os.killpg(os.getpgid(proc.pid), ...)` on timeout/abort so orphaned child kernels never hold VRAM.
- **Decoupled Transfer Retries:** Treat GPU compute exit (`rc == 0`) strictly separately from post-run `rsync`/summary delivery retries; transient network/transfer failures must retry transfer only and NEVER re-run paid GPU compute.
- **Reusable `.agents/` Hook & Gate Template:** See [`references/agent_hooks_and_gates_template.md`](references/agent_hooks_and_gates_template.md) for the standard `hooks.json` schema, stat-cached `200k`/`260k` `session_cap.py`, `post_compact_guard.py`, Two-Plane `ops_nudge.py`, locked gate YAML workflow, and `docs/archive_*/` hygiene.

## Shared Operational Scripts (`scripts/`)
- `gpu_fleet_queue.py`: Zero-setup global cost-aware, cross-project GPU queue dispatcher (`~/.gemini/state/gpu_queue/`) driven by `config/fleet_config.json` + optional auto-discovered overlays, auto-detecting `--project` from CWD under `~/protein-design/<project>`, placing jobs across `work` (`A100`), `cloud` (`RTX 4090`), and Colab (`G4`/`A100`/`L4`, never `T4`/`H100`) with `90%` co-location SM util cap + VRAM safety margins + Colab L4 AF3/RFD4 fallback when VRAM fits (`<= 20,990 MiB`). Managed globally by `gpu-fleet-dispatcher.service`.
- `gpu_fleet_colab_pool.py`: Global zero-setup Colab GPU pool manager (`~/.gemini/state/colab_pool/`, `~/.gemini/state/colab_queue/`) accepting jobs from any project (`gpu-fleet-colab-pool.service`).
- `run_fleet_watchdog_daemon.py`: Global persistent systemd wrapper (`gpu-fleet-watchdog.service`) merging `config/fleet_config.json` + optional discovered overlays, running `fleet_watchdog.py`, and mirroring state.
- `active_mirror_sync.py`: Direct `dst <- src` incremental `rsync` mirror + credit burn guard (`healthy -> warn -> drain -> cutoff`), enforcing `raw_dcd == 0` (`*_protein.dcd` included before `*.dcd`) with zero login-node payload traffic.
- `auto_feed_gpu_queues.py`: Zero-LLM GPU backlog feeder with `fcntl.flock` exclusive locking across read/inspect/enqueue/update, atomic writes, and preserved `skipped`/terminal statuses + exact string types.
- `strip_protein_dcd.py`: Fail-closed `mdtraj` protein-only trajectory stripper with DCD header/`n_atoms` parity check, frame roundtrip check, solvent-leak guard, and optional `--expect-chains`.
- `ca_coord_dedup.py`: Pure-stdlib module + CLI providing `ca_coord_hash(structure_path, decimals=2)` (`0.01 Å` CA SHA-256) and `canonical_seq_key(seqs)` for zero-duplicate backbone and sequence deduplication.
