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
- **Core Pillars:** **(1) Anchor + Filter** (protein surface supplies bulk `ΔG_bind`; glycan acts as chemical/steric selectivity filter), **(2) Desolvation & Entropy** (replace sugar `–OH` shells with `2.7–3.0 Å` directional H-bonds while minimizing frozen glycosidic torsions at `~0.5–1.0 kcal/mol` each), **(3) Convergent Chemistry** (exact 3D placement of `CH–π`, H-bonds, and steric walls; no conserved fold needed).
- **Natural `8`-PDB Structural Benchmarks (`3U4E, 5T3Z, 4TVP, 9Q09, 4FQC, 3SGK, 3SGJ, 5VU0`):**
  - Composite groove (`40%` protein / `60%` glycan BSA split in HIV bNAbs); **in-context "tip-capping" socket** engulfing ONLY **`1–3` terminal sugars** (NEVER wrap closed pocket around tethered `GlcNAc1–GlcNAc2` stem or bury entire branched glycan).
  - **Parallel `CH–π` stacking:** `Trp/Tyr/Phe` at `3.5–4.0 Å` to pyranose `C–H` faces & `3.2–4.7 Å` to exocyclic `C6/C8(NAc)` patches (`3U4E`/`4FQC`); score `CH–π` across **ALL 12 sugars (`D..N`)** (never single branch `H/K/N`, `W11-14`), with interface bias **`W:+2.8, Y:+2.0, blosum_temp=1.5, w_max_count=4, wf_cap_frac=0.08`** (`W11-17`).
  - **`10–20` directional H-bonds** (`2.7–3.0 Å`), **`0` BUNS** post-FastRelax on sugar `–OH`/`NAc`, ordered bridging waters preserved (`gmx MD`), buried/semi-buried **`Arg` bidentate salt bridges** for sialic acid, and **negative steric-exclusion walls** (`3SGK` vs `3SGJ`: `1.13 Å` core-fucose clash against `N162`).
  - **Monovalent & Lock-On Threshold (`W11-18`, `W11-31` GPS Paradox):** Expect monovalent `Kd_1 ~ 10–200 µM`; solo *de novo* (`N_MSA=1`) M1 requires `s4 >= 0.80–0.85` + `CH–π` or `M2` cis-avidity (`s4=0.67` detached `55–82 Å` on intact `994-aa`). **NEVER force `bare < 0.25` on the target domain itself** for an unanchored `N_MSA=1` *de novo* glycan monomer (`W11-31`: `bare=0.12–0.19` stripped protein-surface GPS, causing `s4=0.8330` / `13/13` Part-1 to collapse to `0/5` on `994-aa / 18,499`-row `full994`); pair *de novo* glycan pockets with a **PGT128-style localized protein-neck anchor (`BSA_prot ~ 450–750 Å²`)** OR **detuned `M2` DI/composite (`[-5, -8] kcal/mol`)** and gate **`off_target < 0.20`** instead.

## 2. AF3 / `tmol` / `LigandMPNN` Glyco Rules
- **Official `AF3`/`AF3H` Only (Retired Clones `W11-30`):** **NEVER** deploy uncalibrated open-source AF3 clones (`Boltz-2`, `Protenix`) on glyco-binders (`Protenix` failed `7A_ctl` at `gly_iptm = 0.8614 > 0.25`, `overall = 0.8141`); use official `AF3`/`AF3H` (including DB-free Colab `AF3`/`AF3H`).
- **CCD + `bondedAtomPairs` & Explicit `glycan_chain_ids` (`W11-36`):** Always encode N-glycans via official CCD codes + explicit covalent `bondedAtomPairs` (never SMILES), with explicit mature-chain offsets (`-25 aa`, `N624 = resi 599` / `51`) and verified `glycan_mode` selectors (`score_full994_n523_only_geometry`). Whenever `CA` or other metal/non-sugar ligands coexist (`+CCD:CA` Chain `O`), ALWAYS pass explicit **`glycan_chain_ids=tuple("C..N")`** restricted to sugar chains only so ions are not absorbed into `glycan_chains` (`len=13 != 12` breaking `core_contacted_stereo_ok`) or false-flagged as `gly_clash_22A` (`2.1–2.2 Å` `Q/D/E/N–CA`).
- **Ligand-Scaled Scoring:** Use **`d0_glycan = 4.0 Å`** strictly for ligand/glycan PAE blocks (avoids `d0_protein(n<=27)=1.039 Å` floor), score **`top2_contacted_f_bur_gly >= 0.60`** on non-root sugars (sub-epitope mean, avoiding mobile `N(GAL)` tips), and set **`w5_rmsd_core = 0.0`** (`apo_vs_holo_ca_rmsd <= 1.5 Å`).
- **`LigandMPNN` Mandatory (`W11-20`, `W11-28`):** **NEVER** run protein-only `SolubleMPNN` on glycan-contacting or `Ca2+`-coordinating pockets; pass BOTH **`--ligand_mpnn_use_atom_context 1 --ligand_mpnn_use_side_chain_context 1`** (plus `HETATM CA` element cols `77–78='CA'` and bound sugar `HETATM`) so `parse_all_atoms_flag=True` prevents second-shell clashes with fixed `QDEND`/target sidechains.
- **Raw AF3 vs Post-`tmol` Stereochemistry & `Ca2+` Clash Split:** In `raw_af3_mode=True`, set `nd2_c1_lo = 1.10 Å` (`1.18–1.22 Å` raw compression) and enforce a **HARD VETO (`stereo_hard_fail=True`, `J=-1e6, p_acc=0`, NEVER `best`) on ANY C1 anomer flip in core-stem sugars (`C, D, F, G, H`) OR binder-contacted sugars (`< 4.5 Å`)** (`W11-32`: `A1_step85` `F:BMA` `C1 β->α` scored `s4=0.833` under a soft `-0.50` penalty). Because Cartesian `tmol` FastRelax cannot invert pre-existing peripheral AF3 `F/L/N` C1 chiral flips (`W11-15`), track **uncontacted peripheral tips (`> 4.5 Å`) as soft diagnostics** while enforcing strict post-`tmol` `core_contacted_stereo_ok`, `[1.35, 1.55] Å` `ND2–C1`, and `clash22 == 0`. For `Ca2+` pockets (`W11-24`), never apply a blanket `2.5 Å` sugar-clash cutoff (`Asp.OD2–GAL.O4 = 2.476 Å`): enforce **`<= 2.2 Å`** on the coordinated sugar and **`2.5 Å`** on non-coordinated off-target sugars.

## 3. Ensembles, Metal-Free vs Single `Ca2+` vs Dual `Ca2+`, and Buffers
- [ ] **Ensemble & Competition Gates:** Screen against explicit neighboring-glycan clouds (`ReGlyco` + `glycan_contacts_45 >= 8`) AND simultaneous `full994_dual` (`N523+N624`) + `bare` + `n523_only` (`Stage 1–4` incl. `0` BUNS + `100 ns` apo/holo/escape `gmx MD`).
- [ ] **Metal-Free vs Single `Ca2+` vs Dual `Ca2+` Decision Rule:**
  - **YES to Single `Ca2+` (`Track 3`):** Atomic motif graft (`1AFB` `QPD` / `1KZA` `EPN`, `W11-23`) on terminal `GAL` cis-diol (`-3.5 to -5.5 kcal/mol`); highest wet-lab hit rate without super-lectin cross-reactivity; pair with detuned anchor (`-5 to -8 kcal/mol`) + gentle EDTA elution. Verify `AF3 CCD:CA` vs `-Ca2+` and gate **`apo -Ca2+ pLDDT >= 88`** (*E. coli* `~100 nM Ca2+` cytoplasm trap).
  - **HARD-NO to Dual `Ca2+`:** (`-7 to -10 kcal/mol` on sugar alone) creates a standalone super-lectin grabbing off-site `N523`/serum glycoproteins and complicates *E. coli* apo folding.
  - **Parallel Metal-Free Insurance:** Always run Metal-Free tracks alongside Single `Ca2+` for EDTA/buffer-independent coverage and sialylated/capped glycan fallback.
- [ ] **Strict Buffer Rules (`Ca2+` & Boronate):** Purify/assay Single `Ca2+` binders (`Ni-IMAC + SUMO-His + Ulp1`) in **`20 mM HEPES/MOPS pH 7.4 + 150 mM NaCl + 0.5–2 mM CaCl2`**. Enforce **NO PBS/phosphate** (`Ca3(PO4)2` precipitates), **NO EDTA** / **EDTA-free** protease inhibitors, **NO Tris/glycerol** in sugar/boronate assays, and run a **1-tube LPS-free target `+ 2 mM CaCl2` QC** first.

## 4. Top Glyco-Binder Mistakes Never to Repeat
*(Full evidence & fixes in [`../binder-design/references/anti_patterns.md`](../binder-design/references/anti_patterns.md) Bucket 6 — `S2-01..04`, `S2-09..11`, `W10-03`, `W10-06`, `W11-05`, `W11-08`, `W11-11`, `W11-14`, `W11-15`, `W11-17`, `W11-18`, `W11-20`, `W11-23`, `W11-24`, `W11-30`, `W11-31`, `W11-32`, `W11-36`)*
- [ ] Never design detached free-sugar pockets (`180–1,113` enzyme clashes) or bury whole branched glycans (`0` BUNS violated).
- [ ] Never scope `ch_pi` to one branch (`H/K/N`) or starve Trp via BLOSUM62 (`W:+2.8, Y:+2.0` required).
- [ ] Never run `SolubleMPNN` on glycan/`Ca2+` pockets or unconstrained metal diffusion (`1AFB`/`1KZA` motif + `apo -Ca2+ pLDDT >= 88`).
- [ ] Never infer off-site selectivity from isolated `N523` without simultaneous `full994_dual` competition (`Wave 9` `0/15`).
- [ ] Never fail `tmol_strict_stereo` on uncontacted peripheral `F/L/N` C1 chiral flips.
