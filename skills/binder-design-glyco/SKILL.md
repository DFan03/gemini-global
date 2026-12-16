---
name: binder-design-glyco
description: >-
  Glycan and site-specific N-glycoform binder design rules; invoke AFTER loading
  binder-design (and binder-design-multivalent when AND-gated) for carbohydrate
  docking, AF3/LigandMPNN/tmol glyco scoring, or Metal-Free vs Single-Ca2+ tracks.
---

# Glycan & Site-Specific N-Glycoform Binder Playbook

**Parent skill:** `binder-design` (`~/.gemini/skills/binder-design/SKILL.md` — **load first**; also load `binder-design-multivalent` when AND-gated).
**Full 6-Phase Blueprint:** [`references/glycoform_master_playbook.md`](references/glycoform_master_playbook.md).

## 1. Site-Specific N-Glycoform Physics & `8`-PDB Natural Rules
- **Core Pillars:** **(1) Anchor + Filter** (protein surface supplies bulk `ΔG_bind`; glycan acts as chemical/steric selectivity filter), **(2) Desolvation & Entropy** (replace sugar `–OH` shells with `2.7–3.0 Å` directional H-bonds while minimizing frozen glycosidic torsions at `~0.5–1.0 kcal/mol` each), **(3) Convergent Chemistry, Not Conserved Folds** (`pure α`, `pure β`, and `α+β` are ALL equally welcome — judge strictly on 3D `CH–π`, H-bonds, steric walls, apo rigidity, and `2×` homodimer safety with zero fold-class restrictions).
- **Natural `8`-PDB Structural Benchmarks (`3U4E, 5T3Z, 4TVP, 9Q09, 4FQC, 3SGK, 3SGJ, 5VU0`):**
  - Composite groove (`40%` protein / `60%` glycan BSA split in HIV bNAbs); **in-context "tip-capping" socket** engulfing ONLY **`1–3` terminal sugars** (NEVER wrap closed pocket around tethered `GlcNAc1–GlcNAc2` stem or bury entire branched glycan).
 - **Parallel `CH–π` stacking:** `Trp/Tyr/Phe` at `3.5–4.0 Å` to pyranose `C–H` faces & `3.2–4.7 Å` to exocyclic `C6/C8(NAc)` patches (`3U4E`/`4FQC`); score `CH–π` across **ALL 12 sugars (`D..N`)** (never single branch `H/K/N`, ), with interface bias **`W:+2.8, Y:+2.0, blosum_temp=1.5, w_max_count=4, wf_cap_frac=0.08`**.
  - **`10–20` directional H-bonds** (`2.7–3.0 Å`), **`0` BUNS** post-FastRelax on sugar `–OH`/`NAc`, ordered bridging waters preserved (`gmx MD`), buried/semi-buried **`Arg` bidentate salt bridges** for sialic acid, and **negative steric-exclusion walls** (`3SGK` vs `3SGJ`: `1.13 Å` core-fucose clash against `N162`).

## 2. AF3 / `tmol` / `LigandMPNN` Glyco Rules
- **Official `AF3`/`AF3H` Only (Retired Clones ):** **NEVER** deploy uncalibrated open-source AF3 clones (`Boltz-2`, `Protenix`) on glyco-binders (`Protenix` failed `7A_ctl` at `gly_iptm = 0.8614 > 0.25`, `overall = 0.8141`); use official `AF3`/`AF3H` (including DB-free Colab `AF3`/`AF3H`).
- **Hybrid `LigandMPNN` + `SolubleMPNN` & `RFD4` Native Co-Design Rule:** Score **`RFD4-Proteina` native co-designed sequences FIRST**. **NEVER** run protein-only `SolubleMPNN` on glycan-contacting or `Ca2+`-coordinating pockets, and **NEVER** run `LigandMPNN` unmasked across exposed non-interface surfaces (`5/8` Track 1 `comp1` failed `2x` homodimerization). When re-sequencing any pocket, run **`LigandMPNN`** (`--ligand_mpnn_use_atom_context 1 --ligand_mpnn_use_side_chain_context 1`, `HETATM CA` cols `77–78='CA'`, integer `pdbx_formal_charge='2'` never `'2+'` , bound sugar `HETATM`) inside the `<= 8–10 Å` sugar/metal/interface pocket and polish solvent-exposed non-interface residues with **`SolubleMPNN`** (`--fixed_residues` locking pocket+motif+interface). Always split multi-chain MPNN FASTA on `[:/]` (never `replace(":", "")`) and test parsers on real `Target:Binder` strings.
- **Raw AF3 vs Post-`tmol` Stereochemistry & `Ca2+` Clash Split:** In `raw_af3_mode=True`, set `nd2_c1_lo = 1.10 Å` (`1.18–1.22 Å` raw compression) and enforce a **HARD VETO (`stereo_hard_fail=True`, `J=-1e6, p_acc=0`, NEVER `best`) on ANY C1 anomer flip in core-stem sugars (`C, D, F, G, H`) OR binder-contacted sugars (`< 4.5 Å`)** (: `A1_step85` `F:BMA` `C1 β->α` scored `s4=0.833` under a soft `-0.50` penalty). Because Cartesian `tmol` FastRelax cannot invert pre-existing peripheral AF3 `F/L/N` C1 chiral flips, track **uncontacted peripheral tips (`> 4.5 Å`) as soft diagnostics** while enforcing strict post-`tmol` `core_contacted_stereo_ok`, `[1.35, 1.55] Å` `ND2–C1`, and `clash22 == 0`. For `Ca2+` pockets, never apply a blanket `2.5 Å` sugar-clash cutoff (`Asp.OD2–GAL.O4 = 2.476 Å`): enforce **`<= 2.2 Å`** on the coordinated sugar and **`2.5 Å`** on non-coordinated off-target sugars.

## 3. Ensembles, Metal-Free vs Single `Ca2+` vs Dual `Ca2+`, and Buffers
- [ ] **Ensemble & Competition Gates ( Two-Tier Flexible-Glycan & Explicit-MD Stabilization Standard):**
- [ ] **Metal-Free vs Single `Ca2+` vs Dual `Ca2+` Decision Rule:**
  - **Parallel Metal-Free Insurance:** Always run `Track 4: Deep-Polar-DE` / Metal-Free tracks alongside Single `Ca2+` for EDTA/buffer-independent coverage and sialylated/capped glycan fallback.

## 4. Top Glyco-Binder Mistakes Never to Repeat
*(Full evidence & fixes in [`../binder-design/references/anti_patterns.md`](../binder-design/references/anti_patterns.md) Bucket 6 — `S2-01..04`, `S2-09..11`, , , , , , , , , , , , , , , , , , , , , , , , , , , , , )*
- [ ] Never design detached free-sugar pockets (`180–1,113` enzyme clashes) or bury whole branched glycans (`0` BUNS violated).
- [ ] Never scope `ch_pi` to one branch (`H/K/N`) or starve Trp via BLOSUM62 (`W:+2.8, Y:+2.0` required).
- [ ] Never run `SolubleMPNN` on glycan/`Ca2+` pockets or unconstrained metal diffusion (`1AFB`/`1KZA` motif + `apo -Ca2+ pLDDT >= 88`).
- [ ] Never fail `tmol_strict_stereo` on uncontacted peripheral `F/L/N` C1 chiral flips.
