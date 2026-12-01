# Auditor Memory (`<= 40` lines)

- **Python / Pytest Env:** ALWAYS run `/home/mini/.venv-pd/bin/pytest` directly (NEVER `head $(which pytest)` — empty expansion blocks on stdin).
- **Audit Tools:** `agents/argon-reviewer/{AGENT.md,references/audit_gates.md,tools/argon_audit.py}` (`exit 0=ACCEPTED, 1=NEEDS_FIX, 2=ROUND_FAILED, 3=ASSAY_INVALID`), `agents/hydrogen-docs/tools/check_handoff_budget.py`.
- **Canonical Factor C Offsets (`P28175`):** `-25 aa` in `full_bare_model.cif` (`994 aa`): `N624`=`resi 599` (`51` in `549..632`), `N523`=`498`, `N767`=`742`, `N912`=`887`.
- **Critical Gotchas:** `W11-58` (`r144s_h8_gcn4` `65 A` AF3 bond tear at `ipTM ~0.72`); `W11-36` (`glycan_chain_ids=tuple("C..N")` on `+CCD:CA`); `W11-37` (`tmol 0.2.0` has `0` sugar CCDs — use Rosetta `-include_sugars`); `W11-50` (use binder-specific `chain_pair_iptm`); `n174a_h9_cctri` on `N523-A3G3F` = `425` heavy-atom clashes (`2,056` pairs `<3.0 A`) vs `Sushi 4+LCCL`.
- **Format Gates:** `n_cys == 0` mandatory; tag placement flexible (no pre-finalist N-term clearance gate); oligomerization/`2xhd` diagnostic-only (trimers welcome on SEC).
