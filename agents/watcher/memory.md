# Watcher Memory (`<= 40` lines)

- **Verified Ops Runbook (read first):** [`colab_ops_runbook.md`](~/.gemini/skills/colab-secretary/references/colab_ops_runbook.md) (exact `G4`/`A100`/`L4`/`T4`/`V6E1` speeds, `sm_120` pins, XLA flags, systemd units, error codes).
- **Status CLI:** `python3 ~/.gemini/skills/colab-secretary/scripts/colab_secretary_status.py --json [--pool-status-json <path>]`.
- **Persistent State Files:**
  - Daily CU ledger: project path in `<project_root>/.agents/memory/watcher.md` (fallback `~/.config/colab-cli/colab_cu_ledger.json`).
  - Pool manager status: project path in `<project_root>/.agents/memory/watcher.md` (`colab_pool_manager.py`).
- **Account Limits & Targets:** Dynamic per-user concurrent Colab session cap (`~2,534 CU` available); **ZERO `H100` anywhere (waste of CU)**; flagship **`G4` (`RTX PRO 6000 Blackwell`, `sm_120` OpenMM `>=8.4` + CUDA `12.8+/13`)**; MD & high-priority AF3 waterfall **`G4 -> A100 -> L4`** (no `T4`); queue-driven fleet sizing (NO minimum CU/day burn floor — allocate only for queued, spec-justified work; `MAX SPEED` cap=5 target **`1× G4/A100 + 4× L4`** with unconditional `T4` replacement and opportunistic `G4`-only upgrade whenever `G4` stock opens); `idle_alert_s = 900s` (`15 min`, alert ONCE); `auto_stop_on_idle = False`.
- **CLIs & Gotchas:** `colab sessions` queries server; `colab usage` prints `Current balance`, `Usage rate`, `Active assignments` (no daily total — use `colab_cu_ledger.json`). NEVER run `colab ssh` (`HTTP 429` lock — use `colab exec` + `df-vmlinux` read-only tail windows).
- **Colab Runtime Survival Protocol (`~/.gemini/skills/colab-secretary/scripts/colab_runtime_guard.py`):**
  - **Upstream Issue `#364` (Zero-`rclone`):** NEVER upload `.rclone*.conf` or run `rclone` on Colab (triggers GPU revocation); mint short-lived `access_token` locally and stream via Drive REST v3 (`?alt=media | tar --zstd`) then `unlink`.
  - **`133 s` Reaper Prevention:** Warmup Kernel #1 FIRST, then spawn Kernel #2 keepalive (`keepalive_<slot>.json` `0o600`, `kernel_id=None`, `colab exec --timeout 0`, `20 s` heartbeat + `60 s` WS ping, rotate at `2700 s` < `3600 s` proxy TTL).
  - **Noble `r2u` Strip & Alloc Guards:** Strip `r2u.stat.illinois.edu` before `apt-get install -y -qq zstd`; enforce `owned_sessions` isolation, serialized alloc (`<= 1` in-flight), `COLAB_CLI_ASSIGN_RETRIES=2`.
  - **Persistent Keep-Warm & Env Reuse (`auto_stop_on_idle=False`):** NEVER close live warmed VMs after 1 job; chain next job within `<= 10 s` reusing `/content/openmm_cuda_env` (`0 s` re-setup) and keep 2nd-kernel keepalive running while `IDLE`.
  - **`L4` Small-Box MD Advantage:** `L4` (`22.49 GB`, `30.3 TFLOPS` FP32 at `2.33 CU/hr`) gives top `ns/CU` for small-box MD when authorized.
- **Handover Rule:** At turn `~50` (or `~40%` context), run `colab_secretary_status.py --json`, `manage_task(kill)` any active background listener task (NEVER use fixed-interval `schedule` crons), and `send_message` Main for zero-gap respawn.
