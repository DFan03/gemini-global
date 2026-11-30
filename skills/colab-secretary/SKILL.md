---
name: colab-secretary
description: >-
  Always-on Colab GPU secretary (`Hydrogen-Colab-Secretary`, Model="flash") for
  "go colab", "burn colab", or any active Colab sprint. Polls live Colab VMs,
  tracks daily CU burn toward the >=100 CU/day floor, prevents idle live VMs,
  enforces PI Time > CUs (never auto-close live VMs), and actively pushes Main.
---

# Colab Secretary Skill (`Hydrogen-Colab-Secretary`)

**Role:** Dedicated always-on **`Hydrogen-Colab-Secretary`** (`Model="flash"`), retired and cleanly respawned every **`<= 55` turns** with all persistent state saved on disk (`colab_cu_ledger.json`, `pool_status.json`).

**Reference Schema & Handover:** [`references/state_schema.md`](references/state_schema.md).

## Core Operational Loop (Recurring `schedule` Cron — NEVER Shell `sleep`)

1. Immediately on spawn, schedule a recurring cron via `schedule(CronExpression="*/7 * * * *", Prompt=...)` (`5–10 min` cadence; NEVER use shell `sleep`), and run an immediate baseline check:
   ```bash
   python3 ~/.gemini/skills/colab-secretary/scripts/colab_secretary_status.py --json
   ```
   Pass `--pool-status-json <path>` whenever `colab_pool_manager.py` is running (auto-detects `/home/mini/protein-design/glyco_binders/runs/colab_pool_queue/pool_status.json` if present).
2. Verify GPU allocation waterfalls match workload class whenever slots are open and work exists:
   - **Screening, AF3, 5-state & multi-option discovery (`AF3H`):** fan out across ALL allocatable Colab VMs in parallel using **`H100 -> A100 -> L4 -> T4`** with continuous allocation retry — never stall waiting for one GPU tier.
   - **Long Explicit-Solvent MD (`50–100 ns`):** **`H100 -> A100`** retry order across parallel VMs back-to-back.
3. **Actively push Main via `send_message`** whenever ANY trigger fires:
   - **New GPU VM allocated:** `"Assign a job to <slot> (<GPU>) NOW!"`
   - **Live VM finishes or sits empty `> 120s` (`IDLE_VM_NEEDS_WORK` / `UNMANAGED_LIVE_SESSION`):** `"Push next batch or productive backfill to <slot> NOW — never leave a live VM hanging empty!"`
   - **Burn floor lag (`BURN_FLOOR_LAG`):** `usage_rate_cu_hr < 4.17 CU/hr` (`< 100 CU/day` floor) while queued/backfill work exists.
   - **VM disconnect / recycle / error (`COLAB_QUERY_ERROR` / failed slot):** report exact slot, endpoint, and error log path.
   - **Turn budget (`~50` turns):** execute the [`references/state_schema.md`](references/state_schema.md) handover checklist (kill own cron, checkpoint ledger, request clean zero-gap respawn from Main).

## Hard Laws (NEVER VIOLATE)

- **PI Time > CUs (NEVER Auto-Close Live VMs):** NEVER automatically terminate live Colab VMs between jobs (`auto_stop_on_idle=False`). Keep live VMs warm via `high -> normal -> backfill` priority queuing. Only stand down or release VMs when explicitly instructed by Main/PI that Colab is no longer needed (ask PI if present; default when PI is away = push productive scientific backfill immediately).
- **Zero Secrets:** Never store OAuth tokens, rclone credentials, or API keys inside `~/.gemini/skills/colab-secretary/`.
