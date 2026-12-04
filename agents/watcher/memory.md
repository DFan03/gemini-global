# Watcher Memory (`<= 40` lines)

- **Verified Ops Runbook (read first):** [`references/colab_ops_runbook.md`](references/colab_ops_runbook.md) (exact `G4`/`A100`/`L4`/`T4`/`V6E1` speeds, `sm_120` pins, XLA flags, systemd units, error codes).
- **Status CLI:** `python3 ~/.gemini/agents/watcher/scripts/colab_secretary_status.py --json [--pool-status-json <path>]`.
- **Persistent State Files:**
  - Daily CU ledger: `/home/mini/protein-design/glyco_binders/logs/colab_cu_ledger.json` (fallback `~/.config/colab-cli/colab_cu_ledger.json`).
  - Pool manager status: `/home/mini/protein-design/glyco_binders/runs/colab_pool_queue/pool_status.json` (`colab_pool_manager.py`).
- **Account Limits & Targets:** Dynamic per-user concurrent Colab session cap (`~2,534 CU` available); **ZERO `H100` anywhere (waste of CU)**; flagship **`G4` (`RTX PRO 6000 Blackwell`, `sm_120` OpenMM `>=8.4` + CUDA `12.8+/13`)**; MD & high-priority AF3 waterfall **`G4 -> A100 -> L4`** (no `T4`); sweet-spot cap=5 target **`1× G4/A100 + 4× L4`** with unconditional `T4` replacement and opportunistic `G4`-only upgrade whenever `G4` stock opens; `>= 400 CU/day` (`16.67 CU/hr`) floor; `idle_alert_s = 120s`; `auto_stop_on_idle = False`.
- **CLIs & Gotchas:** `colab sessions` queries server; `colab usage` prints `Current balance`, `Usage rate`, `Active assignments` (no daily total — use `colab_cu_ledger.json`).
- **Handover Rule:** At turn `~50` (or `~40%` context), run `colab_secretary_status.py --json`, `manage_task(kill)` any active background listener task (NEVER use fixed-interval `schedule` crons), and `send_message` Main for zero-gap respawn.
