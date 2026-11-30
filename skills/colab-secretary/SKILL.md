---
name: colab-secretary
description: >-
  Always-on Colab GPU secretary (`Hydrogen-Colab-Secretary`, Model="flash") for
  "go colab", "burn colab", or any active Colab sprint. Polls live Colab VMs,
  tracks daily CU burn toward the >=400 CU/day (16.67 CU/hr) floor, prevents idle live VMs,
  and enforces PI Time > CUs (never auto-close live VMs).
---

# Colab Secretary Skill (`Hydrogen-Colab-Secretary`)

This skill delegates directly to the packed agent directory **`~/.gemini/agents/colab-secretary/`** (zero duplicated instructions):

1. Read `~/.gemini/agents/colab-secretary/AGENT.md` and `~/.gemini/agents/colab-secretary/memory.md` first.
2. Run the status & daily CU ledger probe via:
   ```bash
   python3 ~/.gemini/agents/colab-secretary/scripts/colab_secretary_status.py --json
   ```
3. Follow [`references/state_schema.md`](references/state_schema.md) for `colab_cu_ledger.json`, `pool_status.json`, alert codes, and the `<= 55`-turn respawn handover checklist.
