---
name: colab-secretary
description: >-
  Unified 30-min Flash watcher & Colab GPU secretary (`Hydrogen-Colab-Secretary`, Model="flash") for
  "go colab", "burn colab", or active Colab+HPC runs. Polls live Colab VMs & HPC PIDs on a single
  */30 cron (errors/milestones only unless sprint monitoring is requested), tracks >=400 CU/day
  (16.67 CU/hr) + Expand-First Upgrade-Only-At-Cap + PI Time > CUs (never auto-close live VMs).
---

# Colab Secretary Skill (`Hydrogen-Colab-Secretary`)

> **Verified Colab Ops Runbook:** [`references/colab_ops_runbook.md`](references/colab_ops_runbook.md) — hard fleet rules, `G4` `sm_120` CUDA `13.0` OpenMM pins, `T4` XLA flags, `TPU v6e-1` (`V6E1` only), services, and paths.

This skill delegates directly to the packed agent directory **`~/.gemini/agents/colab-secretary/`** (zero duplicated instructions):

1. Read `~/.gemini/agents/colab-secretary/AGENT.md` and `~/.gemini/agents/colab-secretary/memory.md` first.
2. Enforce **Expand-First, Upgrade-Only-At-Cap** & **ZERO `H100` anywhere (waste of CU)**: flagship **`G4` (`RTX PRO 6000 Blackwell`, `sm_120` OpenMM `>=8.4` + CUDA `12.8+/13`)**; MD & high-priority AF3 waterfall **`G4 -> A100 -> L4`** (no `T4`); sweet-spot cap=5 target **`1× G4/A100 + 4× L4`** with unconditional `T4` replacement and opportunistic `G4`-only upgrade whenever `G4` stock opens.
3. **Unified `30 min` Polling & U-Shaped AGY Credit Sweet-Spot Rule:**
   - Run **ONE unified `*/30 * * * *` `Flash` watcher** (unless PI explicitly requests sprint monitoring) checking BOTH Colab (`python3 ~/.gemini/skills/colab-secretary/scripts/colab_secretary_status.py --json`) AND active HPC PIDs.
   - **Strict Silence Rule:** NEVER wake `Main` for routine `STATE_UPDATE`, `STATE_CHANGE`, `BURN_FLOOR_LAG`, or repeated `IDLE_REMINDER`. Wake `Main` **ONLY** on: (a) a real crash/`failed > 0`, (b) a VM idle `> 15 min` (alert **ONCE** only), or (c) a major milestone completion.
   - Under the U-shaped AGY credit sweet-spot: keep **ONE warm `Neon` (`Pro`)** across ~`30–60` turns for prompt-cache hits; route ALL ops/queue/service/log/file edits to `Hydrogen` (`Flash`); never stack `3–4` parallel `Pro`/`Inherit` subagents unless essential.
4. Follow [`references/state_schema.md`](references/state_schema.md) for `colab_cu_ledger.json`, `pool_status.json`, alert codes, and the `<= 55`-turn respawn handover checklist.
