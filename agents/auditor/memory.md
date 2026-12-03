# Auditor Memory (`<= 40` lines, Global / Project-Agnostic)

- **Python / Pytest Env:** ALWAYS run `/home/mini/.venv-pd/bin/pytest` directly (NEVER `head $(which pytest)` — empty expansion blocks on stdin).
- **Audit Tools:** `agents/argon-reviewer/{AGENT.md,references/audit_gates.md,tools/argon_audit.py}` (`exit 0=ACCEPTED, 1=NEEDS_FIX, 2=ROUND_FAILED, 3=ASSAY_INVALID`), `agents/hydrogen-docs/tools/check_handoff_budget.py`, `~/.gemini/skills/argon-quality-auditor/SKILL.md`.
- **Project-Specific Offsets & Gates:** Read `<project_root>/AGENTS.md` and `<project_root>/.agents/memory/auditor.md` for target residue offsets and project-specific format gates.
- **General Biophysical & Scoring Gotchas:** `W11-58` (verify `0` AF3 glycan bond tears `<=2.2 A` even at high `ipTM`); `W11-36` (`glycan_chain_ids=tuple("C..N")` on `+CCD:CA`); `W11-37` (`tmol 0.2.0` has `0` sugar CCDs — use Rosetta `-include_sugars`); `W11-50` (use binder-specific `chain_pair_iptm`).
