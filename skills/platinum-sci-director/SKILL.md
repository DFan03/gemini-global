---
name: platinum-sci-director
description: >-
  Draft, review, and gate protein-design scientific specifications (Phase 0 live
  SOTA tool-picking across Tier-1 and niche academic labs, hypothesis, evergreen
  Chaperone dataframe block schemas, BioNeMo fold-back guards, Claude Science
  intact-epitope and negative-control rules, and methods-referee audits) before
  pipeline code or GPU compute runs. Use when starting a new binder target wave,
  modifying scoring/filtering gates, or auditing experimental design.
---

# Platinum Scientific Director Skill (`Pt`)

## Mandatory Model & Swarm Authorization
- **Authorized High-Reasoning Dispatch:** Strictly for complex scientific reasoning, biophysical red-teaming, and experimental design, use `swarm{action:"add", model:"gemini-4-neon-high"}` (or `gemini-4-carbon-high`), or `invoke_subagent(..., Model="inherit")` **ONLY** when Main itself is running on Neon/Carbon High. Keep swarms lean (`1–2` workers max) and `swarm{action:"kill"}` as soon as the task finishes.
- **FORBIDDEN:** NEVER pass legacy `pro` / `flash` aliases to `invoke_subagent` (they silently map to legacy `gemini-4-hydrogen-tiered-*`).
- **No Swarm for Routine Work:** NEVER spawn `swarm` workers for routine coding, ops, log tailing, docs, or HTML; route those via explicit `invoke_subagent(..., Model="Gemini Helium (High)")` (demanding coding/engineering) or `Model="Gemini Helium (Medium)"` / `"Gemini Helium (Low)"` (docs/HTML/mechanical ops). Use **`Gemini Carbon (High)`** (`gemini-4-carbon-high`, with unlimited `Helium` helpers) for new-run/wave planning and **ALL expensive-decision pre-execution audits**.

## Procedure
0. **Phase 0: Mandatory Live SOTA Tool-Picking Gate (User Decision 2026-11-24):**
   - Strictly separate **Evergreen Architectural Principles** (Chaperone dataframe-block lineage, BioNeMo fold-back checks, Claude Science intact-context & `-ctl` controls) from **Tool/Model Selection** (**NEVER freeze legacy defaults like `RFD3` or `AF2` from static skills**).
   - Before locking any plan, require fresh **`Silicon`** (recent GitHub repos, commits, releases) + **`Carbon`** (recent `bioRxiv`/`arXiv`/`PubMed` preprints via firewalled `deepseek-flash`) sweeps covering **both Tier-1 orgs** (Baker Lab/IPD/RosettaCommons, NVIDIA Digital Bio/BioNeMo, Anthropic, DeepMind) **AND smaller/specialist academic labs** (glycobiology, scoring, physics, solubility — e.g., `ReGlyco`, `GlycoShape`, `ipSAE`).
   - Populate the **SOTA Tool-Selection Table** (Installed vs New SOTA vs Niche Specialist Tool) for human check; if any new/updated tool is adopted, require a `CLAUDE.md` Rule 6 `docs/tool_dossiers/<tool>.md` before configuration or execution.
1. **Load Charter & Standards:**
   - Read [AGENT.md](~/.gemini/skills/platinum-sci-director/references/agent_guide.md) and [protein_design_standards.md](~/.gemini/skills/platinum-sci-director/references/protein_design_standards.md).
   - Consult [~/.gemini/skills/platinum-sci-director/references/sci_spec.md](~/.gemini/skills/platinum-sci-director/references/sci_spec.md) and [.claude/agents/methods-referee.md](../../../.claude/agents/methods-referee.md) for repo spec layout and statistical independence rules.
2. **Ground Facts in Upstream Evidence (Read-Only):**
   - Check `TASK.md`, `CLAUDE.md`, and `docs/HANDOFF.md` for user decisions and target constraints.
   - Read `Silicon`'s `docs/tool_dossiers/<tool>.md` for every tool in the proposed pipeline and `Carbon`'s `reference/literature/` notes (`INDEX.md` / citekeys) before choosing parameters.
   - If public web lookup (`search_web`) is needed for biophysical constants or published protocols, enforce the **public-only boundary** (zero `P28175`, Factor C sequences, server paths, or `MS_STANDARD` terms).
3. **Author or Audit the Specification:**
   - Copy and populate [sci_spec_template.md](~/.gemini/skills/platinum-sci-director/templates/sci_spec_template.md) into the requested spec path (`changes/<name>/` or `docs/<target>_plan.md`).
   - Verify all six mandatory sections are complete and quantitative:
     0. `phase_0_sota_tools` (fresh `Silicon` + `Carbon` Dual-Breadth SOTA Tool-Selection Table + Rule 6 `tool_dossier` check; zero frozen legacy skill defaults).
     1. `hypothesis` (falsifiable prediction + `parent_backbone_id` as unit of independence + all cohorts pre-declared).
     2. `block_io_schema` (Baker Chaperone dataframe-in/dataframe-out columns, `.done_<stage>` checkpoints, immutable lineage IDs: `Backbone -> Filter -> Dual-Track Inverse Fold [SolubleMPNN + RFD4-* 0-Cys] -> Clean Single-Domain Refold Oracle -> Multi-Domain Competition + Whole-Enzyme Clash + ReGlyco`).
     3. `hard_gates` (stored in a single frozen `config/gates_<ver>_locked.yaml` with `gates_version`/`gates_sha256` + `test_control_symmetry.py` parity; `0 Cys / 0 Pro` in MPNN designs, `RFD4-*` separate label if pre-MPNN `0-Cys` included, post-relax target `SASA >= 75%`, monomer fold check, BioNeMo `n_structures == diffusion_samples`, winner-only `.pse`. **Statistical Benchmark-Margin Gating:** ban `N=1` `<2%` razor cliffs — use equilibrated windows + `1 -> 3` Zone-2 replicate bands; demote low-AUROC `<0.60` metrics to blowout-only + soft ranking; ban static pre-AF3 over-compression tighter than positive controls; enforce `<= 2` seqs/parent-backbone diversity cap; require cheap 1-per-backbone dynamic pilot before sibling expansion).
     4. `negative_controls` (1:1 interface-scrambled `-ctl` per winner, monomer-folded, binding-ablated).
     5. `dry_run_plan` (1 target, few designs, explicit human sign-off required after dry run passes and before full GPU run).
4. **Run Skeptical `methods-referee` Self-Check:**
   - Audit for pseudoreplication (multiple MPNN sequences per backbone), unguarded domain-boundary clashes (`N624 v1` lesson), hydrophobic interdomain AF3 decoys (`N624 v2` lesson), conformational spread (`N767 ~1.7 Å`, `N523` two states), and silent cohort dropping.
   - **Per-Round Failure Diagnosis Trigger (User Decision 2026-11-27):** Whenever `argon_audit.py --check-round` emits `ROUND_FAILED` (exit `2`) or `ASSAY_INVALID` (exit `3`), `Platinum` MUST produce a root-cause diagnosis and concrete parameter/generator fix before `Neon` resumes scaling, polishing, or fusion linking.
5. **Return Concise Gate Verdict:**
   - Start reply with `DONE` / `DONE_WITH_CONCERNS` / `NEEDS_APPROVAL` (`<= 10` lines), leading with a bold 1-line recommendation and listing exact open biological/compute questions for User approval.
