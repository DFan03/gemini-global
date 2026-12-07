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

## Related Skills & Reference Router

| Domain / Task | Resource | Purpose |
|---|---|---|
| **3-State MD & Turnover Physics** | [`references/three_state_turnover_physics.md`](references/three_state_turnover_physics.md) | `State 1 -> 2 -> 3` protocols, protonation, `50 ns` plateaus, `idecomp=1`, SMD checks |
| **Zymogen, Tag & Bench Handover** | [`references/wetlab_handover_and_validation.md`](references/wetlab_handover_and_validation.md) | Pro-cap/tag geometry, `P1'–P2'` cleavage, `pI`/liability audit, AA-only `.xlsx` |
| **Site Evidence & Confidence Ledger** | [`../evidence-map-builder/SKILL.md`](../evidence-map-builder/SKILL.md) | Maintain living residue-level SAR & confidence tiers before mutating |
| **Literature SAR & FTO Verification** | [`../literature-research/SKILL.md`](../literature-research/SKILL.md) | Quote-verified prior art, kinetic baselines, and freedom-to-operate (FTO) |
| **Structural & AF3 Safety Gates** | [`../binder-design/SKILL.md`](../binder-design/SKILL.md) | Shared AF3 multi-seed hygiene, intact-target rule, and `2×` homodimer bans |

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

### Law 4 — Dual-Line Orthogonal Design + `2/2` Seed & `50 ns` Plateau Discipline
- **Orthogonal Design Lines:** Pair **Line 1** (surgical site-directed / motif edits informed by the living evidence map) with **Line 2** (generative loop/pocket remodeling targeting steric/glycan wedges while freezing the catalytic core).
- **Pre-MD Structural Gates:** Require 2-state AF3 pass on **both active mature enzyme and zymogen/pro-complex**, plus apo surface aggregation safety (`SAP <= 1.20× WT`) and intact catalytic-core `RMSD`.
- **Harmonic-Well Alignment & Seed Repeatability:** Screen `State 1` via reactive-distance harmonic-well occupancy (`d_eq`, `< 4.5 Å` dwell) and anti-stickiness (`ΔContacts(Parked − Reactive)`), demanding **`2/2` independent seed repeatability**.
- **`50 ns` Plateau Confirmation:** Advance passing leads to `50 ns` unbiased MD and evaluate stability over the **`20–50 ns` plateau window** to catch late catalytic-dyad drift, water flooding, or persistent exosite clamping missed by `10 ns` runs.

### Law 5 — Wet-Lab Realism (Maturation, Tag Placement, Solubility & Merit-Only Orders)
- **Zymogen & Cleavage Audit:** Model pro-peptide maturation explicitly; inspect `P1'–P2'` cleavage-junction residues and include fast-vs-slow cleavage pilots or stub controls whenever N-terminal edits alter the protease site.
- **Bound-Complex Tag Geometry:** Measure N- and C-terminal distance to the bound macromolecular substrate before choosing tag placement. Whenever the C-terminus approaches the substrate interface or a retained tag shifts theoretical `pI` into the assay/storage pH window, place a **cleavable N-terminal `10×His` on the pro-cap** and purify via **`0 mM EDTA` reverse-IMAC** to yield a tag-free mature enzyme.
- **Sequence & Formulation Hygiene:** Audit `NG` deamidation hotspots (prefer `NA`/`QG`), surface oxidation/self-reactivity, and theoretical `pI` vs storage and reaction pH.
- **Merit-Only, AA-Only Orders:** Enforce **`0` quota-padding** across design lines (promote strictly by multi-gate merit), deliver **amino-acid (`AA`) sequences only** (no codon-optimized DNA), and define fair single-condition head-to-head WT/Benchmark wet-lab SOPs.

### Law 6 — Pre-Order MD Validation Proof
Before ordering genes, compile a visual **MD Control Cross-Validation Proof** demonstrating:
1. Clean separation of **Positive**, **Dead Negative**, and **Published Benchmark** controls.
2. Rejection of known **negative-SAR kill-switches** (mutations known experimentally to kill activity or trap product).
3. Quantitative **two-method agreement** (e.g., unbiased `ΔE_turnover` vs geometry dwell or optional SMD `r >= 0.85`) and **`2/2` replicate precision**.
4. Explicit statement of **classical fixed-charge MD limits** (no explicit bond-making/breaking QM/MM barrier, fixed protonation state per trajectory, finite-box concentration effects).

---

## Gate Summary Matrix

| Stage | Primary Observable / Gate | Pass Criterion | Disqualifying Failure Mode |
|---|---|---|---|
| **Phase 0 Controls** | `Positive`, `Dead`, `Benchmark` | Rank order & failure mechanism reproduced on intact substrate | Controls unseparated or tested on cropped stubs |
| **Pre-MD AF3** | Active + Zymogen AF3, `SAP` | Core `RMSD` intact, pro-cap shields cleft, `SAP <= 1.20× WT` | Apo misfolding, exposed hydrophobic patch, blocked maturation |
| **`State 1` Screen** | `d_eq`, `< 4.5 Å` dwell, `ΔContacts` | Productive well in `2/2` seeds, `ΔContacts(Parked−Reactive) <= 0` | Exosite Velcro trapping or instant unbinding |
| **`State 2` (`50 ns`)** | Dyad geometry, Bürgi–Dunitz, water | Stable over `20–50 ns` plateau in both co-substrate protonations | Late `20–50 ns` dyad drift or hydrolytic water flooding |
| **`State 3` (`50 ns`)** | `ΔE_turnover`, `idecomp=1` | `ΔG_post > ΔG_pre` (release), no persistent rim clamp (`<= -2.0 kcal/mol`) | Product inhibition / persistent exosite clamping |
| **Wet-Lab Audit** | `P1'–P2'`, tag distance, `pI`, `NG` | Tag-free mature enzyme (`0 mM EDTA`), `|pI − pH| >= 1.0`, `0` filler | C-term steric clash, cleavage stall, `pI` precipitation |

---

## Deliverable Standards Before Wet-Lab Order

Every synthesis freeze package must contain four concise, verified artifacts:
1. **Merit-Only, AA-Only Order Table (`.xlsx`):** Full expression-ready AA and cleaved mature AA, length, `MW`, `pI`, tag/cleavage note, and deduplicated footnotes (`0` quota filler, `0` codon-optimized DNA).
2. **MD Control Cross-Validation Proof:** Visual proof separating `Positive / Dead / Benchmark` controls, rejecting negative-SAR kill-switches, showing two-method concordance (`r >= 0.85` if SMD included) and `2/2` seed variance, plus explicit classical-MD limits.
3. **Visual Trajectory & Trace Atlas:** Self-contained HTML summary + PyMOL `.pse` scenes illustrating `State 1 -> 2 -> 3` poses, `20–50 ns` distance/contact traces, and `idecomp=1` release profiles.
4. **Fair Single-Condition Wet-Lab SOP:** Concise bilingual/bench protocol covering `0 mM EDTA` reverse-IMAC tag removal, cleavage verification, storage buffer, and one shared head-to-head assay condition against `WT` and `Benchmark`.

---

## Common Anti-Patterns (Never Do These)

- **Affinity-Only Screening:** Ranking variants solely by `State 1` binding `ΔG` without `State 3` release — creates dead-end product-inhibited traps.
- **Cropped Substrate Shortcuts:** Modeling a peptide or single-domain stub when native N-glycans or adjacent domains form the actual steric wedge.
- **Single-Seed or `10 ns` Truncation:** Promoting single-seed hits or `10 ns` runs that mask `20–50 ns` catalytic-dyad collapse or water flooding.
- **HMR or Unverified Protonation:** Using `dt = 4.0 fs` HMR or blind `tleap` protonation on catalytic dyads/triads or titratable co-substrates.
- **Blind Terminal Tags & Line Quotas:** Appending a C-terminal `6×His` near the substrate interface, or padding weak design lines to hit arbitrary numerical quotas.

---

## End-to-End Execution Checklist

### Phase 0 — Calibration, Literature & Evidence Map
- [ ] Simulate and separate `Positive`, `Dead Negative`, and `Published Benchmark` controls on intact full-length substrates.
- [ ] Record residue-level mutational evidence and confidence tiers in [`../evidence-map-builder/SKILL.md`](../evidence-map-builder/SKILL.md).
- [ ] Verify literature SAR, assay conditions, and freedom-to-operate (FTO) boundaries via [`../literature-research/SKILL.md`](../literature-research/SKILL.md).

### Phase 1 — Dual-Line Design & 2-State Structural Screening
- [ ] Generate **Line 1** (surgical site/motif edits) and **Line 2** (generative loop/pocket remodeling with catalytic floor frozen).
- [ ] Pass 2-state AF3 (`active + zymogen` maturation fold), `SAP <= 1.20× WT`, and shared structural safety gates ([`../binder-design/SKILL.md`](../binder-design/SKILL.md)).

### Phase 2 — Unbiased `State 1 -> 2 -> 3` Screening & `50 ns` Confirmation
- [ ] Screen `State 1` harmonic-well alignment (`d_eq`, `< 4.5 Å`, `ΔContacts`) across `2/2` independent seeds (`dt = 2.0 fs`, zero HMR).
- [ ] Confirm `State 2` dual-protonation co-substrate catalysis and `State 3` product release (`ΔE_turnover = ΔG_post − ΔG_pre`, `idecomp=1`) over `20–50 ns` plateaus.
- [ ] Produce the **MD Control Cross-Validation Proof** (controls separated, negative SAR rejected, two-method concordance, replicate spread, classical-MD limits).

### Phase 3 — Wet-Lab Audit & Merit-Only Bench Handover
- [ ] Audit `P1'–P2'` protease cleavage (fast/slow pilots + stub controls), bound-complex tag proximity (`10×His` on pro-cap + `0 mM EDTA` reverse-IMAC), `pI` vs storage/assay pH, `NG` deamidation, and surface self-reactivity.
- [ ] Freeze a **merit-only (`0` filler), AA-only** gene roster with deduplicated `.xlsx` footnotes, concise bilingual bench SOP, and visual trajectory/trace atlas ([`references/wetlab_handover_and_validation.md`](references/wetlab_handover_and_validation.md)).
