# Site-Specific N-Glycoform Binder Design: 6-Phase Master Playbook

Canonical, end-to-end engineering playbook for designing and evolving site-specific N-glycoform binders. Referenced by [`../SKILL.md`](../SKILL.md).

---

## Core Reality Check (Thermodynamic & Structural Foundation)
- **Target Goal:** Achieve site-specific AND glycoform-specific recognition at a single glycosylated Asn site (rejecting both the bare aglycone target and identical glycans at off-target Asn sites).
- **Thermodynamic Law ("Anchor + Filter"):** A monomeric carbohydrate-binding pocket alone typically binds in the `10–200 µM` regime due to glycosidic conformational entropy (`-TΔS`, `~0.5–1.0 kcal/mol` per frozen torsion) and sugar hydroxyl desolvation penalties. Supply the bulk of `ΔG_bind` via a **detuned protein–protein anchor**, and use the N-glycan strictly as a **chemical and steric selectivity filter**.
- **Architectural Rule on Linkers:** Avoid **flexible `GS`-linkers** between independent domains (entropic coupling loss + off-site roaming onto decoy glycosites). Prefer **Single-Domain Rigid Composite** interfaces or **Short/Rigid Dual-Tethered Domain Insertion** (`Host_1 – L1 – Guest – L2 – Host_2`).

---

## Phase 1 — Target Preparation & Input Hygiene
1. **Intact Full-Length Context & Disulfide Integrity:** Start from the intact full-length glycoprotein (or a verified disulfide-complete, non-hinged module with `0` unmitigated hydrophobic cut scars and `0` unpaired Cys).
2. **Ensemble Glycan Conformational Clouds:** Never model a single static sugar conformer. Build an explicit conformational ensemble of the target glycan AND all neighboring off-target glycans (`ReGlyco` / MD rotamer clouds) to map solvent accessibility, steric cones, and inter-site distances.
3. **CCD + `bondedAtomPairs` & Explicit Numbering:** Encode every N-glycan using official CCD residue codes and explicit covalent `bondedAtomPairs` (never SMILES). Record mature-chain numbering offsets explicitly relative to UniProt.
4. **Zero-Leakage MSA Policy:** Strip `pairedMsa=""` on *de novo* or chimeric templates to prevent spurious cross-species co-evolutionary pull onto endogenous target receptors; retain clean unpaired MSAs only for validated natural domains with appropriate pocket-column masking on `-ctl` constructs.

---

## Phase 2 — Scaffold & Topology Architecture (Tier-1 vs Tier-2)
- **Architecture Priority (No Flexible `GS`-Linkers):**
  1. **Single-Domain Rigid Composite:** One unified rigid domain (`apo_pLDDT >= 88`, `apo_ca_rmsd <= 1.5 Å`) contacting both the target protein surface (`~40%` BSA) and the target N-glycan (`~60%` BSA).
  2. **Short/Rigid Dual-Tethered Domain Insertion:** If two modules are required (`M1` glycan + `M2` anchor), insert the guest into a surface-exposed host loop (`d(N,C) <= 12 Å`) via short rigid/semi-rigid tethers (`5–10 aa`) rather than a floppy linear `GS`-linker.
- **Glycan-Recognition Track Options:**
  - **Tier-1 (Metal / Covalent-Assisted Track):**
    - **Metal-Free vs Single `Ca2+` vs Dual `Ca2+` Rule:**
      - **YES to Single `Ca2+`:** Shallow `QPD`-style `Ca2+`-bridged cis-diol coordination on terminal galactose (`-3.5 to -5.5 kcal/mol`); highest wet-lab hit rate without standalone super-lectin cross-reactivity; pair with a detuned protein anchor (`-5 to -8 kcal/mol`) for low-nM AND-gate selectivity + built-in gentle EDTA elution.
      - **HARD-NO to Dual `Ca2+`:** (`-7 to -10 kcal/mol` on a single sugar) creates a standalone super-lectin that cross-reacts with off-site glycans (e.g., `N523`) independently of the protein anchor and complicates *E. coli* apo folding.
      - **Parallel Metal-Free Insurance:** Always run Metal-Free tracks alongside Single `Ca2+` for EDTA/buffer-independent coverage and sialylated/capped glycan fallback.
    - **Covalent / Reversible-Covalent Track:** Boronate / benzoboroxole cis-diol capture (requires strict reagent compatibility; see Phase 6).
  - **Tier-2 (*De Novo* 2–3 Sugar "Tip-Capping" Socket):**
    - Rigid high-`Tm` scaffold + directed-evolution second-shell H-bond buttresses keeping the deep polar cavity pre-organized and open in apo ("socket over a plug").
    - Engulf ONLY a **`1–3` sugar terminal motif** (capping conformational entropy cost); NEVER wrap a closed pocket around the tethered `GlcNAc1–GlcNAc2` stem.

---

## Phase 3 — Atomic-Level Interface Chemistry
1. **Parallel `CH–π` Stacking:** Position `Trp` / `Tyr` / `Phe` indole/phenolic faces parallel to axial pyranose `C–H` faces (`3.5–4.0 Å`) and against exocyclic `C6` / `C8(NAc)` hydrophobic patches (`3.2–4.7 Å`, as in `3U4E` / `4FQC`). Score `CH–π` across ALL sugar chains (`D..N`), not a single sub-branch.
2. **Dense Bidentate & Directional H-Bond Network:** Form **`10–20` directional H-bonds (`2.7–3.0 Å`)** using `Asp`, `Glu`, `Asn`, `Gln`, `Arg`, and backbone amides/carbonyls to replace the sugar hydroxyl hydration shell.
3. **Charged / Acidic Epitope Recognition (e.g., Sialic Acid / Neu5Ac):** Pair carboxylate moieties with **buried/semi-buried `Arg` bidentate salt bridges** + flanking `Tyr`/`Ser` H-bonds (`0` uncompensated buried charges).
4. **Ordered Bridging Waters:** Account for conserved structural water bridges mediating `sugar–protein` H-bonds during MD refinement rather than stripping all solvent blindly.

### Track 4: `Deep-Polar-DE` (Co-Primary Metal-Free Deep-Embedded Pocket Directed Evolution)
- **Co-Primary Status (NEVER Discard Metal-Free Binders):** Run `Track 4: Deep-Polar-DE` alongside Tier-1 Single-`Ca2+`. Deeply embedded metal-free pockets (`optc_composite_029`/`025`, `A2_step26`) achieve full hydroxyl satisfaction (`0 BUNS_gly_OH`) via physics-driven directed evolution.
- **Physics Polar Interface Energy Objective:** Drive evolutionary scoring with **`ΔE_polar_gly = (E_complex - E_binder - E_target)[binder <-> glycan]`** summed over **`hbond_sc + hbond_bb_sc + fa_elec`**, **strictly excluding `binder <-> protein` terms** so MCMC cannot reward-hack by farming `Sushi4` salt bridges.
- **Mandatory 6 Anti-Hack & Evolution Guards (Phases 3–4):**
  1. **Explicit `BUNS_gly_OH` Penalty:** Count and penalize any buried (`SASA < 5 Å²`) sugar `–OH` or `NAc` lacking a valid H-bond (`<= 3.2 Å, >= 120°`), driving `0 BUNS_gly_OH`.
  2. **`fa_rep_gly` Clash Brake:** Penalize repulsive `binder–glycan` steric overlap smoothly so H-bond gains never pack into sugar rings.
  3. **2-Shell Buttressing (`interface_dist = 8.0 Å`):** Co-design both 1st-shell sugar contacts and 2nd-shell H-bond buttresses (`8.0 Å` shell) to keep the deep pocket open and rigid in apo (`apo_pLDDT >= 88, apo_ca_rmsd <= 1.2 Å`).
  4. **Capped Protein-Neck Anchor (`BSA_prot ∈ [450, 850] Å²`):** Preserve localized `Sushi4` protein-surface anchoring inside `[450, 850] Å²` (avoiding both bare GPS loss `< 250 Å²` and anchor dominance `> 900 Å²` / `< -9 kcal/mol`).
  5. **Hard Core-Sugar Stereo Veto (`W11-32`):** Immediate hard fail (`J = -1e6, p_acc = 0`) on any C1 anomer inversion in core-stem (`C, D, F, G, H`) or contacted (`< 4.5 Å`) sugars.
  6. **True Plateau Convergence (`W11-27`):** Stop evolution via plateau convergence (`max_steps = 250, patience = 45` across `>= 2` seed rotations), never mid-ascent fixed-step truncation.

---

## Phase 4 — Positive vs. Negative Design & The Over-Anchored Ceiling
- **Positive Design State:** Target glycoprotein with the exact target N-glycoform (`+target_glyco`), requiring simultaneous composite engagement of the glycan and the adjacent protein anchor patch.
- **Negative Design Counter-States:**
  1. **Aglycone Bare Target (`-bare`):** Unglycosylated protein at the target Asn site.
  2. **Off-Target Glycosites (`-offsite_only`, `-dual`):** Identical N-glycan anchored at neighboring Asn sites on the intact protein.
  3. **Alternative / Undesired Glycoforms (`-Man3`, `-biantennary`, `-fucosylated`):** Unwanted sugar topologies rejected via **rigid steric-exclusion walls** (`1.0–1.5 Å` clash against forbidden substituents, e.g., `3SGK` vs `3SGJ` `1.13 Å` fucose clash against `N162`).
- **Over-Anchored Ceiling (`ΔG_anchor` Guardrail):**
  - Calibrate the protein–protein anchor contribution strictly into **`-5 to -8 kcal/mol` (`Kd_2 ~ 0.5–5 µM`, NEVER stronger than `-9 kcal/mol`)**.
  - An anchor stronger than `-9 kcal/mol` binds the bare aglycone target tightly regardless of glycan status (**Anchor-Dominance Trap**). Rank attenuation mutations by `StaB-ddG` + `ThermoMPNN-D` + `tmol` concordance (never standalone `AF3 ipTM`).

---

## Phase 5 — 4-Stage Computational Filtering & Explicit MD Gate
Every candidate promoted toward synthesis must pass all 4 sequential stages (`0` sequence `N-X-S/T` sequons, `0 Cys`, `0 Pro` in *de novo* regions):

| Stage | Assay / Tool | Hard Pass Criteria |
|---|---|---|
| **Stage 1 — Static & Ensemble Clash** | `FullBare` + `ReGlyco` glycan cloud (`5–50+` conformers) | **`0` heavy-atom clashes (`< 2.2 Å`)** against intact target backbone & neighboring off-site glycan conformational clouds; `0` `N-X-S/T` sequons. |
| **Stage 2 — FastRelax & `0` BUNS** | `tmol` / Cartesian `FastRelax` + `hbonds` / `BUNS` audit | **`0` buried unsatisfied polar atoms (`0 BUNS`)** on both sugar `–OH`/`NAc` groups and pocket sidechains; post-relax `ND2–C1` `[1.35, 1.55] Å`, intact sugar rings (peripheral C1 flips logged separately), `apo_pLDDT >= 85–88`, `homodimer_ipSAE < 0.30 & ipTM < 0.25`. |
| **Stage 3 — Apo + Holo Explicit MD** | `100 ns` explicit-solvent `gmx MD` (apo & holo) | **Apo:** Pocket stays open/pre-organized without inward collapse (`apo_ca_rmsd <= 1.5 Å`). **Holo:** Target glycan H-bonds, `CH–π` stacks, and protein anchor contacts persist over trajectory; ordered bridging waters preserved. |
| **Stage 4 — Off-Target Escape MD** | `100 ns` explicit-solvent `gmx MD` on bare & decoy states | Rapid dissociation / instability on aglycone bare target and off-target glycoforms (`ΔG_target << ΔG_bare`, `ΔG_target << ΔG_decoy`). |

---

## Phase 6 — Wet-Lab Directed Evolution & Assay Reagent Rules
1. **Combinatorial Multi-Site Mutagenesis:** Use site-saturation / combinatorial libraries across second-shell H-bond buttresses, rim `CH–π` aromatics, and steric-exclusion wall positions (preserving first-shell core fold).
2. **Multi-Decoy Counter-Selection (Yeast Display / Phage / Mammalian):** Sort positively on the target glycoform-specific glycoprotein ONLY after/against parallel negative depletion on **(a) bare aglycone protein**, **(b) off-site glycosite mutants (e.g., `Asn->Gln`)**, and **(c) competing undesired glycoforms**.
3. **Kinetic `k_off` Off-Rate Gating:** Screen/sort by **dissociation rate (`k_off`)** using cold bare/decoy competitor chase so transient bare-anchor binders wash off rapidly (`t_1/2 < 1 s`) while true composite glycoform binders remain locked.
4. **Strict Buffer, Control & Reagent Compatibility Rules:**
   - **Un-Detuned (`R0`) Wet-Lab Benchmark Controls:** Always include **`2–3` un-detuned (`R0`, full-strength `M2`) positive controls** alongside detuned `R1/R2` AND-gate leads to benchmark fold/affinity geometry.
   - **Tier-1 Single `Ca2+` Cis-Diol (`QPD`, `0 Cys / 0 Pro`, `apo -Ca2+ pLDDT >= 88` for *E. coli*):** Ni-IMAC + SUMO-His + Ulp1 is naturally EDTA-free; run purification and binding in **`20 mM HEPES/MOPS pH 7.4 + 150 mM NaCl + 0.5–2 mM CaCl2`**. Enforce **NO PBS/phosphate** (`Ca3(PO4)2` precipitates), **NO EDTA** / **EDTA-free** protease inhibitors, **NO Tris/glycerol** in sugar assays, and run a **1-tube LPS-free target `+ 2 mM CaCl2` compatibility check** first.
   - **NO Tris or Glycerol** in buffers for **boronate / covalent cis-diol** binders (Tris and glycerol cis-diols competitively poison boronate active sites; use HEPES/MOPS without polyols).
   - Express **tagless or via cleavable SUMO-His** whenever un-cleaved terminal `His6` tags brush flexible domains in apo AF3/MD.

---

## Absolute NO-GO Checklist (Immediate Rejection)
- [ ] **NO** flexible `GS`-linkers connecting independent modules where rigid composite or short/rigid dual-tethered domain insertion is viable.
- [ ] **NO** over-anchored protein–protein module stronger than **`-9 kcal/mol`** (must sit in **`-5 to -8 kcal/mol`**).
- [ ] **NO** buried unsatisfied sugar hydroxyls (**`> 0 BUNS`** post-FastRelax).
- [ ] **NO** deep purely hydrophobic sugar pockets (unpaid desolvation) or purely polar pockets lacking `CH–π` stacks.
- [ ] **NO** wrapping a closed deep pocket around the tethered `GlcNAc1–GlcNAc2` stem or burying the entire branched N-glycan.
- [ ] **NO** accidental `N-X-S/T` glycosylation sequons, unpaired `Cys`, or unwaived `Pro` in *de novo* designs.
- [ ] **NO** **Dual `Ca2+`** coordination (`-7 to -10 kcal/mol` standalone super-lectin trap; Single `Ca2+` only + parallel Metal-Free insurance).
- [ ] **NO** `EDTA`, `PBS/phosphate`, or EDTA-containing protease inhibitors with `Ca2+`-dependent binders, and **NO** `Tris`/`Glycerol` with sugar/boronate assays.
