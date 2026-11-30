# Colab-Secretary Memory (`<= 40` lines)

- **Status CLI:** `python3 ~/.gemini/agents/colab-secretary/scripts/colab_secretary_status.py --json [--pool-status-json <path>]`.
- **Persistent State Files:**
  - Daily CU ledger: `/home/mini/protein-design/glyco_binders/logs/colab_cu_ledger.json` (fallback `~/.config/colab-cli/colab_cu_ledger.json`).
  - Pool manager status: `/home/mini/protein-design/glyco_binders/runs/colab_pool_queue/pool_status.json` (`colab_pool_manager.py`).
- **Account Limits & Targets:** Dynamic per-user concurrent Colab session cap (`~2,534 CU` available); **Expand-First, Upgrade-Only-At-Cap** (add concurrent VMs up to the real dynamic account limit whenever queued work exists; ONLY drain/upgrade lowest-tier VMs after hitting the session cap while below `400 CU/day` = `16.67 CU/hr`); `idle_alert_s = 120s`; `auto_stop_on_idle = False`.
- **CLIs & Gotchas:** `colab sessions` queries server; `colab usage` prints `Current balance`, `Usage rate`, `Active assignments` (no daily total — use `colab_cu_ledger.json`).
- **Handover Rule:** At turn `~50`, run `colab_secretary_status.py --json`, `manage_task(kill)` own cron, and `send_message` Main for zero-gap respawn.
