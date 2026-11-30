---
name: colab-secretary
description: >-
  Always-on Colab GPU secretary (`Hydrogen-Colab-Secretary`, Model="flash") for
  "go colab", "burn colab", or any active Colab sprint. Polls live Colab VMs,
  tracks daily CU burn toward the >=400 CU/day (16.67 CU/hr) floor, prevents idle live VMs,
  and enforces Expand-First, Upgrade-Only-At-Cap + PI Time > CUs (never auto-close live VMs).
---

# Colab Secretary Skill (`Hydrogen-Colab-Secretary`)

> **Verified Colab Ops Runbook:** [`references/colab_ops_runbook.md`](references/colab_ops_runbook.md) — hard fleet rules, `G4` `sm_120` CUDA `13.0` OpenMM pins, `T4` XLA flags, `TPU v6e-1` (`V6E1` only), services, and paths.

This skill delegates directly to the packed agent directory **`~/.gemini/agents/colab-secretary/`** (zero duplicated instructions):

1. Read `~/.gemini/agents/colab-secretary/AGENT.md` and `~/.gemini/agents/colab-secretary/memory.md` first.
2. Enforce **Expand-First, Upgrade-Only-At-Cap** & **ZERO `H100` anywhere (waste of CU)**: flagship **`G4` (`RTX PRO 6000 Blackwell`, `sm_120` OpenMM `>=8.4` + CUDA `12.8+/13`)**; MD & high-priority AF3 waterfall **`G4 -> A100 -> L4`** (no `T4`); sweet-spot cap=5 target **`1× G4/A100 + 4× L4`** with unconditional `T4` replacement and opportunistic `G4`-only upgrade whenever `G4` stock opens.
3. Run the status & daily CU ledger probe via:
   ```bash
   python3 ~/.gemini/agents/colab-secretary/scripts/colab_secretary_status.py --json
   ```
4. Follow [`references/state_schema.md`](references/state_schema.md) for `colab_cu_ledger.json`, `pool_status.json`, alert codes, and the `<= 55`-turn respawn handover checklist.
