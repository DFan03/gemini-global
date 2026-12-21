---
name: enzyme-engineering
description: >-
  Universal catalytic enzyme-engineering playbook for semi-rational or hybrid
  redesign of substrate scope, turnover rate, selectivity, pH/thermostability,
  or cofactor/linker tolerance across proteases, transferases, ligases,
  glycosidases, and oxidoreductases. Always load before catalytic design,
  3-state MD turnover scoring, zymogen/tag engineering, or wet-lab enzyme orders.
---

# Enzyme Engineering Playbook (3-State Turnover & Wet-Lab Realism)

**Scope & Distinction:** Invoke this skill for **semi-rational or hybrid catalytic enzyme engineering** — modifying an existing catalytic scaffold's substrate scope, turnover rate (`k_cat`/`K_M`), regio/stereoselectivity, pH/thermal stability, or co-substrate/linker tolerance. For pure *de novo* non-catalytic binding scaffolds, use [`../binder-design/SKILL.md`](../binder-design/SKILL.md).

**Wet-Lab-Scarce / Heavy-Compute-Per-Tube Regime (`N = 10–20` tubes/round):** Our bottleneck is slow wet-lab throughput (`N = 10–20` constructs per cycle), **not** dry-lab compute. Every ordered slot must target the `90–100%` reliability regime via heavy multi-gate computational filtering per tube—explicitly rejecting Big-Tech `15–50%` hit-rate volume-gambling habits.

## Related Skills & Reference Router

| Domain / Task | Resource | Purpose |
|---|---|---|
| **3-State MD & Turnover Physics** | [`references/three_state_turnover_physics.md`](references/three_state_turnover_physics.md) | `State 1 -> 2 -> 3` protocols, protonation, `50 ns` plateaus, `idecomp=1`, SMD checks |
| **Zymogen, Tag & Bench Handover** | [`references/wetlab_handover_and_validation.md`](references/wetlab_handover_and_validation.md) | Pro-cap/tag geometry, `P1'–P2'` cleavage, `pI`/liability audit, AA-only `.xlsx` |
| **Site Evidence & Confidence Ledger** | [`../evidence-map-builder/SKILL.md`](../evidence-map-builder/SKILL.md) | Maintain living residue-level SAR & confidence tiers before mutating |
| **Literature SAR & FTO Verification** | [`../literature-research/SKILL.md`](../literature-research/SKILL.md) | Quote-verified prior art, kinetic baselines, and freedom-to-operate (FTO) |
| **Structural & AF3 Safety Gates** | [`../binder-design/SKILL.md`](../binder-design/SKILL.md) | Shared AF3 multi-seed hygiene, intact-target rule, and `2×` homodimer bans |
| **Cross-Project Gates** | [`references/cross_project_gates.md`](references/cross_project_gates.md) | Design hygiene, MD-screening physics, wet-lab data audit promoted from projects |

---

## Core Laws (6 Non-Negotiable Gates)

### Law 1 — Control-First Calibration on Intact Substrates
Never design or rank a single mutation until three baseline controls are simulated and separated on **intact, full-length, native multi-chain/glycosylated substrates** (never cropped single-domain stubs):
- **Positive Control:** Wild-type (WT) enzyme + native/permissive substrate (establishes productive catalytic geometry, attack distance/angle, and turnover release floor).
- **Dead Negative Control:** WT enzyme + target/bulky/sterically hindered substrate (plus a catalytic-null active-site mutant where needed) to diagnose the exact steric, electrostatic, or glycan-wedge failure mode.
- **Published Benchmark Control:** Known literature gain-of-function mutant on the target substrate, proving the scoring pipeline reproduces real experimental rank order before screening new variants.

### Law 2 — Full 3-State Turnover Cycle (`State 1 -> State 2 -> State 3`)
Never optimize substrate binding affinity alone — tight binding without post-catalysis loosening traps the enzyme in **product inhibition**:
- **`State 1` (Substrate Docking & Productive Alignment):** Reach the catalytic pocket without off-pathway exosite trapping.
- **`State 2` (Covalent / Ternary Catalysis):** Preserve catalytic dyad/triad geometry, co-substrate access, and reactive-water exclusion over sustained equilibrium dynamics.
- **`State 3` (Product Release):** Confirm post-reaction conformational loosening and pocket ejection (`ΔE_turnover = ΔG_post − ΔG_pre > 0` toward release, or net destabilization of product relative to substrate).

### Law 3 — Pure Physical Unbiased MD First
Evaluate every finalist via **unbiased explicit-solvent MD** before trusting any heuristic or fast proxy:
- **Integrator & Protonation:** Use standard `dt = 2.0 fs` (no hydrogen mass repartitioning [HMR] shortcuts for catalytic kinetics/proton-transfer geometries) with crystal-verified active-site and co-substrate protonation states.
- **Unbiased Pre/Post Energetics:** Compute unbiased `MM-GBSA` binding energies (`ΔG_pre` in `State 1` vs `ΔG_post` in `State 3`, yielding `ΔE_turnover = ΔG_post − ΔG_pre`) alongside per-residue decomposition (`idecomp=1`) to separate true catalytic-pocket release from finite-box surface grazing.
- **Optional SMD Policy:** Keep Steered MD (SMD) strictly optional for illustrative unbinding movies or secondary cross-validation (requiring `r >= 0.85` correlation against unbiased release metrics); never replace unbiased `State 1 -> 2 -> 3` MD with pulling work alone.

### Law 4 — Dual-Line Orthogonal Design, Pre-GPU Gates & `50 ns` Plateau Discipline
- **Orthogonal Design Lines & Low-N Wildcard Cap:** Pair **Line 1** (surgical site-directed / motif edits informed by the living evidence map) with **Line 2** (generative loop/pocket remodeling targeting steric/glycan wedges while freezing the catalytic core). In low-N (`10–20` tube) rounds, cap de novo / partial-diffusion wildcards (`Line 2`) at **`<= 2–4` wildcard slots max** (never blindly split `50/50`), seeded preferentially via low-noise local partial diffusion (`<= 4–6` aa) around wet-lab-proven hit backbones, and require `Line 2` candidates to beat `Line 1` by a clear risk-adjusted margin across all dry-lab gates.
- **Ramachandran `(\phi,\psi)` Glycine Audit (CPU-Seconds, Pre-Design):** Audit backbone dihedrals of all catalytic-flanking and remodeled-loop glycines before mutating or keeping them: (i) freeze obligate positive-`\phi` (`\alpha_L`) glycines (mutating causes silent expression/folding kills), (ii) preserve glycines required for active steric clearance, and (iii) evaluate `G -> A/S/P` rigidification on solvent-facing `\alpha_R/\beta` glycines to lower loop entropy and boost `k_cat`/`T_m`.
- **Pre-GPU Designer–Critic & Inverse-Folding Robustness Gates:**
  - *Independent Critic Audit (before GPU AF3/MD):* Run an automated audit right after generative/inverse-folding design verifying: (i) oligomer / pro-cap interface contacts, (ii) the catalytic-loop H-bond network, and (iii) indel-safe residue numbering.
  - *Inverse-Folding Ensemble Check:* Run a `5–10` sequence `LigandMPNN` ensemble AF3 stability check on remodeled pockets/loops to kill fragile AF3 hallucinations before MD.
  - *2-State AF3 & `TI1` Binary Rejector:* Require 2-state AF3 pass on **both active mature enzyme and zymogen/pro-complex**, plus `SAP <= 1.20× WT` and intact catalytic-core `RMSD`. Use AF3 covalent / tetrahedral-intermediate (`TI1`) geometry strictly as a **binary pre-MD sanity rejector**—**never** as a ranking score (over-packing `TI1` degrades `State 1` binding or `State 3` product release).
- **Fast Tiered Virtual LOO + pLM Expression Veto (Minutes, NOT MD):** Do **NOT** run apo MD on leave-one-out (LOO) reversions (`~75` single-mutant reversions are too expensive). Instead, run a **Tier 1 (`< 5 min` total across all finalists)** zero-shot narrow-subfamily pLM / MSA log-likelihood + `ThermoMPNN` `ΔΔG` sweep across every single-mutation LOO reversion to strip out silent expression-killers and zero-gain passenger mutations before synthesis; run **Tier 2** fast single-reversion AF3 **only** on the few edits flagged by Tier 1. Classify **narrow-subfamily pLMs as a zero-tube dry-lab fitness/expression veto ONLY**—never as a multi-dozen-mutation sequence-leap generator for non-natural substrates (where evolutionary homology opposes the engineered function).
- **Harmonic-Well Alignment, Statistical Margin & `50 ns` Plateau Confirmation:** Screen `State 1` via reactive-distance harmonic-well occupancy (`d_eq`, `< 4.5 Å` dwell) and anti-stickiness (`ΔContacts(Parked − Reactive)`), demanding **`2/2` independent seed repeatability**. Ban `N=1` single-trajectory `<2%` razor cliffs (use equilibrated windows + `1 -> 3` Zone-2 replicate bands); demote low-AUROC (`<0.60`) metrics to blowout-only + soft ranking (never primary hard kill); ban static pre-AF3 cutoffs tighter than frozen positive controls; enforce `<= 2` seqs/parent-backbone diversity cap and a cheap 1-per-backbone dynamic pilot before sibling expansion. Advance passing leads to `50 ns` unbiased MD and evaluate stability over the **`20–50 ns` plateau window** to catch late catalytic-dyad drift, water flooding, or persistent exosite clamping missed by `10 ns` runs.

### Law 5 — Wet-Lab Realism, Tiered Bench Triage & Low-N Falsification
- **Zymogen & Cleavage Audit:** Model pro-peptide maturation explicitly; inspect `P1'–P2'` cleavage-junction residues and include fast-vs-slow cleavage pilots or stub controls whenever N-terminal edits alter the protease site.
- **Bound-Complex Tag Geometry:** Measure N- and C-terminal distance to the bound macromolecular substrate before choosing tag placement. Whenever the C-terminus approaches the substrate interface or a retained tag shifts theoretical `pI` into the assay/storage pH window, place a **cleavable N-terminal `10×His` on the pro-cap** and purify via **`0 mM EDTA` reverse-IMAC** to yield a tag-free mature enzyme.
- **Sequence & Formulation Hygiene:** Audit `NG` deamidation hotspots (prefer `NA`/`QG`), surface oxidation/self-reactivity, and theoretical `pI` vs storage and reaction pH.
- **Merit-Only, AA-Only Orders:** Enforce **`0` quota-padding** across design lines (promote strictly by multi-gate merit, keeping `Line 2 <= 2–4` wildcards max in `10–20` tube rounds), and deliver **amino-acid (`AA`) sequences only** (no codon-optimized DNA).
- **Zero-Upfront-Tax Tiered Wet-Lab Assay Triage & Pre-Registered Post-Mortem:**
  - *Tier 1 (Upfront on ALL ordered tubes):* Run **only** the single core head-to-head target-activity assay + routine expression/purity check (`SDS-PAGE`/`A280`). Never burden the bench with upfront active-site titrations or multi-timepoint curves across every tube.
  - *Tier 2 (Conditional on `2–4` selected tubes ONLY, post-primary readout):* Run (a) **one** early pre-saturation kinetic time point on the top `2–3` hits to separate true `k_cat` below endpoint ceiling, and (b) a small-substrate / active-site check **only** on `1–2` puzzling "high-expression, zero-activity" duds.
  - *Pre-Registered Low-N (`N < 50`) Post-Mortem:* Before unblinding each round, pre-register a simple **"A vs A+mutation" paired mechanistic falsification checklist** (pooling historical negatives to avoid Berkson selection-bias range restriction); explicitly **ban** fitting multi-feature ML weights on `N < 50`.

### Law 6 — Pre-Order MD Validation Proof
Before ordering genes, compile a visual **MD Control Cross-Validation Proof** demonstrating:
1. Clean separation of **Positive**, **Dead Negative**, and **Published Benchmark** controls.
2. Rejection of known **negative-SAR kill-switches** (mutations known experimentally to kill activity or trap product).
3. Quantitative **two-method agreement** (e.g., unbiased `ΔE_turnover` vs geometry dwell or optional SMD `r >= 0.85`), **benchmark-margin calibration** (no static cutoffs tighter than positive controls, no `N=1` `<2%` razor cliffs, low-AUROC `<0.60` metrics demoted to blowout-only), and **replicate precision** (`2/2` or `1 -> 3` Zone-2 bands).
4. Explicit statement of **classical fixed-charge MD limits** (no explicit bond-making/breaking QM/MM barrier, fixed protonation state per trajectory, finite-box concentration effects).

---

## Gate Summary Matrix

| Stage | Primary Observable / Gate | Pass Criterion | Disqualifying Failure Mode |
|---|---|---|---|
| **Phase 0 Controls** | `Positive`, `Dead`, `Benchmark` | Rank order & failure mechanism reproduced on intact substrate | Controls unseparated or tested on cropped stubs |
| **Pre-GPU & Glycine** | `(\phi,\psi)` Gly audit, Critic, `5–10×` MPNN | `\alpha_L` Gly frozen, interface/H-bond/numbering valid, pocket stable | Killed `\alpha_L` Gly, broken pro-cap/numbering, AF3 hallucination |
| **Pre-MD AF3** | Active + Zymogen AF3, `TI1` rejector, `SAP` | Core `RMSD` intact, pro-cap shields cleft, `TI1` viable, `SAP <= 1.20× WT` | Apo misfolding, `TI1` used for ranking, exposed hydrophobic patch |
| **Virtual LOO Trim** | Tier-1 pLM/`ThermoMPNN` + Tier-2 AF3 | All LOO reversions audited (`< 5 min`, zero apo MD); killers/passengers stripped | Apo MD on `~75` reversions, or pLM used as sequence-leap generator |
| **`State 1` Screen** | `d_eq`, `< 4.5 Å` dwell, `ΔContacts` | Productive well in `2/2` seeds, `ΔContacts(Parked−Reactive) <= 0` | Exosite Velcro trapping or instant unbinding |
| **`State 2` (`50 ns`)** | Dyad geometry, Bürgi–Dunitz, water | Stable over `20–50 ns` plateau in both co-substrate protonations | Late `20–50 ns` dyad drift or hydrolytic water flooding |
| **`State 3` (`50 ns`)** | `ΔE_turnover`, `idecomp=1` | `ΔG_post > ΔG_pre` (release), no persistent rim clamp (`<= -2.0 kcal/mol`) | Product inhibition / persistent exosite clamping |
| **Wet-Lab & Triage** | `P1'–P2'`, tag, `pI`, Tier-1/2 SOP | Tag-free (`0 mM EDTA`), `Line 2 <= 2–4`, Tier-1 core assay + pre-registered `A vs A+mut` | `50/50` quota padding, upfront bench titration tax, ML fit on `N < 50` |

---

## Deliverable Standards Before Wet-Lab Order

Every synthesis freeze package must contain four concise, verified artifacts:
1. **Merit-Only, AA-Only Order Table (`.xlsx`):** Full expression-ready AA and cleaved mature AA, length, `MW`, `pI`, tag/cleavage note, and deduplicated footnotes (`0` quota filler, `0` codon-optimized DNA).
2. **MD Control Cross-Validation Proof:** Visual proof separating `Positive / Dead / Benchmark` controls, rejecting negative-SAR kill-switches, showing two-method concordance (`r >= 0.85` if SMD included) and `2/2` seed variance, plus explicit classical-MD limits.
3. **Visual Trajectory & Trace Atlas:** Self-contained HTML summary + PyMOL `.pse` scenes illustrating `State 1 -> 2 -> 3` poses, `20–50 ns` distance/contact traces, and `idecomp=1` release profiles.
4. **Tiered Wet-Lab SOP & Pre-Registered Falsification Sheet:** Concise bilingual/bench protocol covering `0 mM EDTA` reverse-IMAC tag removal, Tier-1 single core assay + `SDS-PAGE`/`A280` across all tubes, conditional Tier-2 checks on `2–4` tubes only, and a pre-registered `"A vs A+mutation"` paired falsification checklist (`N < 50` safe).

---

## Common Anti-Patterns (Never Do These)

- **Affinity-Only Screening:** Ranking variants solely by `State 1` binding `ΔG` without `State 3` release — creates dead-end product-inhibited traps.
- **Cropped Substrate Shortcuts:** Modeling a peptide or single-domain stub when native N-glycans or adjacent domains form the actual steric wedge.
- **Single-Seed or `10 ns` Truncation:** Promoting single-seed hits or `10 ns` runs that mask `20–50 ns` catalytic-dyad collapse or water flooding.
- **HMR or Unverified Protonation:** Using `dt = 4.0 fs` HMR or blind `tleap` protonation on catalytic dyads/triads or titratable co-substrates.
- **Blind Terminal Tags, `50/50` Line Quotas & Upfront Bench Taxes:** Appending a C-terminal `6×His` near the substrate interface, splitting `50/50` instead of capping `Line 2` at `<= 2–4` wildcards in low-N rounds, or taxing every ordered tube with upfront titrations/multi-timepoint kinetics.
- **Misusing `TI1`, pLMs, LOO Apo MD, or Low-N ML:** Ranking variants by `TI1` packing, generating multi-dozen-mutation leaps for non-natural substrates with narrow-subfamily pLMs, running apo MD on `~75` LOO reversions instead of `< 5 min` pLM/`ThermoMPNN` sweeps, or fitting multi-feature ML weights on `N < 50` rounds.

---

## End-to-End Execution Checklist

### Phase 0 — Calibration, Literature & Evidence Map
- [ ] Simulate and separate `Positive`, `Dead Negative`, and `Published Benchmark` controls on intact full-length substrates.
- [ ] Record residue-level mutational evidence and confidence tiers in [`../evidence-map-builder/SKILL.md`](../evidence-map-builder/SKILL.md).
- [ ] Verify literature SAR, assay conditions, and freedom-to-operate (FTO) boundaries via [`../literature-research/SKILL.md`](../literature-research/SKILL.md).

### Phase 1 — Dual-Line Design, Pre-GPU Audits & 2-State Structural Screening
- [ ] Run CPU-seconds **Ramachandran `(\phi,\psi)` glycine audit** (freeze `\alpha_L` positive-`\phi` glycines and steric-clearance glycines; test `G -> A/S/P` on solvent-facing `\alpha_R/\beta` glycines).
- [ ] Generate **Line 1** (surgical site/motif edits) and **Line 2** (low-noise `<= 4–6` aa partial diffusion around hit backbones, capped at `<= 2–4` wildcards max in `10–20` tube rounds).
- [ ] Run automated **Critic audit** (oligomer/pro-cap contacts, catalytic-loop H-bonds, indel-safe numbering) + **`5–10×` `LigandMPNN` ensemble AF3 check** before GPU MD.
- [ ] Pass 2-state AF3 (`active + zymogen`), `TI1` **binary sanity rejector** (never rank by `TI1`), `SAP <= 1.20× WT`, and shared structural safety gates ([`../binder-design/SKILL.md`](../binder-design/SKILL.md)).

### Phase 2 — Unbiased `State 1 -> 2 -> 3` Screening, `50 ns` Confirmation & Virtual LOO Trim
- [ ] Screen `State 1` harmonic-well alignment (`d_eq`, `< 4.5 Å`, `ΔContacts`) across `2/2` independent seeds (`dt = 2.0 fs`, zero HMR).
- [ ] Confirm `State 2` dual-protonation co-substrate catalysis and `State 3` product release (`ΔE_turnover = ΔG_post − ΔG_pre`, `idecomp=1`) over `20–50 ns` plateaus.
- [ ] Run **Tier-1 virtual LOO (`< 5 min`, zero apo MD)** via narrow-subfamily pLM + `ThermoMPNN` `ΔΔG` across all single-mutation reversions (with Tier-2 AF3 only on flagged edits) to strip expression-killers and zero-gain passengers.
- [ ] Produce the **MD Control Cross-Validation Proof** (controls separated, negative SAR rejected, two-method concordance, replicate spread, classical-MD limits).

### Phase 3 — Wet-Lab Audit, Tiered Assay Triage & Pre-Registered Post-Mortem
- [ ] Audit `P1'–P2'` protease cleavage (fast/slow pilots + stub controls), bound-complex tag proximity (`10×His` on pro-cap + `0 mM EDTA` reverse-IMAC), `pI` vs storage/assay pH, `NG` deamidation, and surface self-reactivity.
- [ ] Freeze a **merit-only (`0` filler, `Line 2 <= 2–4`), AA-only** gene roster with deduplicated `.xlsx` footnotes, Tier-1/Tier-2 tiered bench SOP, pre-registered `"A vs A+mutation"` falsification checklist, and visual trajectory/trace atlas ([`references/wetlab_handover_and_validation.md`](references/wetlab_handover_and_validation.md)).
