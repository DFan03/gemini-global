# Cross-Project Enzyme-Engineering Gates (target-agnostic)

Rules promoted from individual projects; each applies unchanged to any enzyme-engineering project. Numeric thresholds are set per project in `<project_root>/AGENTS.md`. Binder/structure/audit counterparts: `~/.gemini/skills/binder-design/references/cross_project_gates.md`.

## Design Hygiene
- Declare every numbering scale (UniProt vs structure vs construct) and its offsets once in the evidence ledger, and never mix scales in scripts, filters, or reports. (origin: mTGase)
- Pass the frozen-position list to every generator (fixed positions) and every scorer as a hard filter, and exclude frozen positions from interface/rim selection. (origin: mTGase)
- Ban poly-Gly runs in designed/remodeled sequences (maximum run length set per project), add zero new N-glycosylation sequons, and enforce the project's Cys-count policy on every candidate. (origin: mTGase)
- Use one compatible force-field family across protein, glycan, and ligand; never mix incompatible families in one system. (origin: mTGase)

## MD Screening Physics
- Fix steric/non-productive anchor geometry first (geometry before energetics); single-trajectory MM-GBSA omits -TΔS, so use it only as a relative ranker, never as a literal affinity. (origin: mTGase)
- Compensate a removed interaction with the same interaction type (hydrophobic for hydrophobic, polar for polar), with a sum-only fallback. (origin: mTGase)
- Run automatic early-stop-on-unbinding in unbonded/pre-covalent MD (abort thresholds set per project) so GPU time funnels only to candidates that stay engaged before covalent MD, SMD, and multi-seed AF3. (origin: mTGase)

## Wet-Lab Data Audit
- Never treat overloaded, nicked/partially processed, or load-unmatched assays as clean ground truth for conversion, degree of labeling, or deamidation; re-verify construct-ID mapping between slides, tables, and order sheets (ID shifts), and track pending assays explicitly. (origin: mTGase)
- Literature-evidence scoring and trap checklist: `~/.gemini/skills/literature-research/references/confidence_rubric.md`.
