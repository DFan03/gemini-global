---
name: colab-secretary
description: >-
  Zero-token passive event-listener & Colab GPU secretary (`Watcher`, helium/flash) for
  "go colab", "burn colab", or active Colab+HPC runs. Uses a blocking Python event-listener
  background task (`IsDaemon=False`) that checks GPUs/queues every ~60s for 0 tokens and exits
  ONLY on real events (DONE/FAIL/ERROR/STUCK/QUEUE_LOW/idle), plus Expand-First
  Upgrade-Only-At-Cap + PI Time > CUs (never auto-close live VMs).
---

# Colab Secretary Skill (`Watcher`)

> **Verified Colab Ops Runbook:** [`references/colab_ops_runbook.md`](references/colab_ops_runbook.md) — hard fleet rules, `G4` `sm_120` CUDA `13.0` OpenMM pins, `T4` XLA flags, `TPU v6e-1` (`V6E1` only), services, and paths.

This skill delegates directly to the packed agent directory **`~/.gemini/agents/watcher/`** (zero duplicated instructions):

1. Read `~/.gemini/agents/watcher/AGENT.md` and `~/.gemini/agents/watcher/memory.md` first.
2. Enforce **Expand-First, Upgrade-Only-At-Cap** & **ZERO `H100` / ZERO `T4` anywhere**: flagship **`G4` (`RTX PRO 6000 Blackwell`, `sm_120` OpenMM `>=8.4` + CUDA `12.8+/13`)**. **Default Colab policy (`2026-12-03`, 4× RTX 4090 cloud node online):** allocate **`G4 -> A100` ONLY** (do NOT allocate `L4`, `T4`, or `H100`; reserve Colab strictly for large-VRAM runs that 24 GB RTX 4090s cannot handle), with opportunistic `G4`-only upgrade whenever `G4` stock opens. **`MAX SPEED` override (explicit PI directive ONLY):** only when the PI explicitly says **`MAX SPEED`**, widen the Colab waterfall to **`G4 -> A100 -> L4`** alongside the 4× RTX 4090 cloud node (cap=5 target `1× G4/A100 + 4× L4` with unconditional `T4` replacement; still ZERO `T4` and ZERO `H100`).
3. **Zero-Token Passive Event-Listener Law & U-Shaped AGY Credit Sweet-Spot Rule:**
   - **NEVER use a fixed-interval `schedule` cron (`*/30 * * * *`)** to poll Colab VMs or HPC jobs. Instead, run a lightweight blocking Python event-listener script (e.g. `wait_for_gpu_event.py`) as a non-daemon background task (`run_command`, `WaitMsBeforeAsync=500`, `IsDaemon=False`) that checks Colab (`python3 ~/.gemini/skills/colab-secretary/scripts/colab_secretary_status.py --json`) and active HPC PIDs/queues every ~`60s` for free (`0` tokens), stays completely silent while healthy/busy, and **exits ONLY when a real event occurs** (`DONE`, `FAIL`, `ERROR`, `STUCK`, `QUEUE_LOW`, or GPU idle `> 15 min`).
   - React immediately when the background task exits, handle the event, and re-arm the listener.
   - **Strict Silence Rule:** NEVER wake `Main` for routine `STATE_UPDATE`, `STATE_CHANGE`, burn-floor lag (retired `2026-11-30`), or repeated `IDLE_REMINDER`. Wake `Main` **ONLY** on: (a) a real crash/`failed > 0`, (b) a VM/GPU idle `> 15 min` (alert **ONCE** only), or (c) a major milestone completion.
   - Under the U-shaped AGY credit sweet-spot: keep **ONE warm `Coder` (`Gemini Helium (High)`)** across `<= 25–30` turns for prompt-cache hits (hard cap `200k` routine / `260k` high-tier); route ALL ops/queue/service/log/file edits to `Writer` (`Gemini Helium (Low)` / `Gemini Helium (Medium)`); never stack `3–4` parallel `Gemini Neon (High)`/`Gemini Carbon (High)` subagents unless essential.
4. **Permanent Colab Runtime Survival Protocol (`scripts/colab_runtime_guard.py`):** ALWAYS import or invoke `python3 ~/.gemini/skills/colab-secretary/scripts/colab_runtime_guard.py` for any Colab pool/worker:
   - **Zero-`rclone` Drive REST (Upstream `google-colab-cli` Issue `#364`):** NEVER install/run `rclone` or upload `.rclone*.conf` to Colab (triggers GPU revocation). Mint short-lived `access_token` locally via `mint_drive_access_token()` and stream via `build_drive_rest_extract_snippet()` (`Drive v3 ?alt=media | tar --zstd -xf - -C /`, then immediate `unlink`).
   - **Dedicated 2nd-Kernel WebSocket Keepalive (`133 s` Reaper Prevention):** Launch Kernel #1 warmup FIRST, then spawn Kernel #2 via `spawn_second_kernel_keepalive()` (`keepalive_<slot>.json` `0o600` with `kernel_id=None, session_id=None`, `colab exec --timeout 0`, `20 s` heartbeat + `60 s` WebSocket ping, rotating at `2700 s` before `3600 s` proxy-token expiry; keeps `connections >= 1, execution_state: busy` so `/tun/m/` never reaps detached workers at `~133 s`).
   - **Ubuntu 24.04 Noble `r2u` Strip + Isolation:** Run `build_noble_r2u_strip_cmd()` before `apt-get install -y -qq zstd` (bypasses `60–90 s` `r2u.stat.illinois.edu` hang); enforce `owned_sessions` isolation, serialized alloc (`<= 1` in-flight), `COLAB_CLI_ASSIGN_RETRIES=2`, and `df-vmlinux` read-only tail windows (ZERO `colab ssh` -> zero `HTTP 429`).
   - **Persistent Keep-Warm & One-Time Env Reuse Law (`auto_stop_on_idle=False`):** NEVER close a live warmed VM after finishing a job (`assert_persistent_keep_warm(False)`). Chain the next job onto the same warmed VM within `10 s` reusing `/content/openmm_cuda_env` with `0 s` re-setup, and keep the 2nd-kernel WebSocket keepalive running even while `IDLE` so warm VMs survive queue gaps until explicitly stopped.
   - **Small-Box MD `L4` Advantage:** `L4` (`22.49 GB`, `30.3 TFLOPS` FP32 at `2.33 CU/hr`) delivers high `ns/CU` for small-box MD when authorized (`MAX SPEED` or explicit `L4` MD pools).
   - **Global Fleet Dispatcher Integration:** Colab pools (`tgfb-colab-pool.service`, etc.) act as a backend for the global fleet queue (`~/.gemini/skills/it-ops/scripts/gpu_fleet_queue.py`); when `gpu_fleet_queue.py` routes `af3`/`rfd4`/`md` jobs to Colab, it hands the task JSON to the pool queue rather than spawning Colab VMs directly.
5. Follow [`references/state_schema.md`](references/state_schema.md) for `colab_cu_ledger.json`, `pool_status.json`, alert codes, and the `<= 55`-turn respawn handover checklist.
