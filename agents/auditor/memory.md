# Auditor Memory (`<= 40` lines, Global / Project-Agnostic)

- **Python / Pytest Env:** Run pytest on `work` via `ssh work` using the project's env under `/data/dongli/miniforge3/envs/<env>/bin/pytest` (check `<project_root>/.agents/memory/auditor.md`; NEVER run `head $(which pytest)` — empty expansion blocks on stdin; `prd-ai` is non-compute `agy` runspace & sole SSH bridge).
- **Audit Tools:** `~/.gemini/skills/argon-quality-auditor/{SKILL.md,references/audit_gates.md,templates/audit_verdict_template.md}`; project tools `~/.gemini/skills/argon-quality-auditor/tools/argon_audit.py` (`exit 0=ACCEPTED, 1=NEEDS_FIX, 2=ROUND_FAILED, 3=ASSAY_INVALID`) and `~/.gemini/skills/hydrogen-documentator/tools/check_handoff_budget.py` where present.
- **Project-Specific Offsets & Gates:** Read `<project_root>/AGENTS.md` and `<project_root>/.agents/memory/auditor.md` for target residue offsets and project-specific format gates.
- **General Biophysical & Scoring Gotchas:** verify `0` AF3 glycan bond tears `<=2.2 A` even at high `ipTM`; `glycan_chain_ids=tuple("C..N")` on `+CCD:CA`; `tmol 0.2.0` has `0` sugar CCDs — use Rosetta `-include_sugars`; use binder-specific `chain_pair_iptm`.
