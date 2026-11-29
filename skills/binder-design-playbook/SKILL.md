---
name: binder-design-playbook
description: Living master playbook for protein, glycan, and heterobivalent AND-gate binder design; invoke BEFORE target cropping, AF3/AF3H/BindCraft/RFdiffusion/MPNN setup, scoring/validation, fusion/linker topology design, or failure post-mortems.
---

# Global Binder Design Playbook & Living Lessons

## Living Playbook Update Rule (MANDATORY)
Whenever **ANY** new workflow flaw, scoring bug, AF3/diffusion artifact, or biophysical mistake is discovered in any binder project:
1. **IMMEDIATELY** append a dated row to [`references/incident_ledger.md`](references/incident_ledger.md) with quantitative evidence, root cause, and permanent fix.
2. Add or refine the corresponding hard gate in **Sections 1–7** below (canonical 6-phase blueprint: [`references/glycoform_master_playbook.md`](references/glycoform_master_playbook.md)).
3. After `Argon` audit, run `gemini-sync` so `linuxbox` and `Mac` stay synchronized (ZERO API keys, OAuth tokens, MS occupancy data, internal IPs/hostnames, or PII).

---

## Section 1 — Target Cropping, Hydrophobic Cut-Scar Gate & Drift Forensics

### Pre-Crop Hard Checklist
- [ ] **Boundary & Disulfide Audit:** Compare candidate crop against intact full-length structure (`< 5 Å` inter-domain contacts across cut boundaries, per-residue `ΔHydrophobic_SASA`). Verify **0 unpaired Cys (`SG–SG < 3.0 Å`)** (e.g., cut Factor C `Sushi5` before `C727–C860` at `726`).
- [ ] **Step-0 Apo Rigidity & Seed Pre-Screen (`30 s – 2 min`):** Run apo AF3 on any multi-domain crop before RFD4 (`RMSD <= 2.0–2.5 Å`; NEVER AF3-template a hinged interface like `LCCL<->Sushi4` `15.30 Å`). Check all starting seeds directly against `FullBareStericMap` (not cropped `arm2` alone, which missed `12` clashes) AND run a mandatory `2-min` 2-seed Step-0 AF3 pre-screen before `120`-step `AF3H` (`41.13 Å` jump guard).
- [ ] **Hard Cut-Scar Ban:** Reject any crop exposing **`>= 3` newly exposed buried hydrophobic residues OR `ΔHydrophobic_SASA > 250 Å²`** unless mitigated below.
- [ ] **Patch SASA & Void Audit:** Verify anchor patch Shrake-Rupley SASA & `%` hydrophobic surface (`>= 1,100 Å²` BSA capacity; polar-only `0.5%` hyd `Cavity 1` capped at `1,068 Å²`). Include all `12` glycan sugars & `0` omitted walls inside `R_void <= 28 Å` (use `real_seq`; never `inert_ser` OOD walls).

### 3 Approved Crop Mitigations (pick one before GPU launch)
1. **Clean Linker Crop + CPU Intact Steric Shell:** Cut at natural inter-domain linkers (`ΔHydrophobic_SASA ≈ 0 Å²`, e.g., `Sushi4 + N624`) AND enforce whole-target steric exclusion via a CPU `full_bare` clash shell (excluding verified disordered loops like `630..669` [`pLDDT 35–58`] from rigid-apo clash).
2. **Retain Natural Capping Domain:** Keep the native partner domain burying the cut face (`0` exposed scars; fold `RMSD <= 1.5 Å`).
3. **Intact Full-Length Target:** Design and validate directly on the intact full-length protein (`full994`).

### Mandatory Off-Target Drift Forensic Protocol
**NEVER infer fold-class bans (e.g., `REQUIRE_ALL_BETA=1`, which caused Wave 3's `0/70` drought) from cropped-target drift until all 4 checks pass:**
- [ ] Map drifted contacts onto cut-exposed boundary residues (`< 5 Å` to excised domains; `<411` cut exposed `21` buried `CTLD` res / `7` hyd).
- [ ] Run inert/dead controls (`r5_ctl`, `GB1`) on the **exact same crop** (`91%` `r5_ctl` `CTLD` drift exposed AF3 vacuum-packing).
- [ ] Inspect target MSA depth (`median`/`min`) and template coverage on the off-target domain.
- [ ] Re-validate on intact full-length protein + orthogonal `tmol 0.2.0` (`-7.12 REU` confirmed true pocket vs drift; retract false charge rules).

---

## Section 2 — AF3 / `AF3H` Anti-Overfitting, Sequence Projection & Scoring Integrity

- [ ] **Multi-Seed Anti-Overfitting & MCMC Calibration:**
  - NEVER accept single-seed MCMC/hallucination (`B2_ntf2_04_full` collapsed `0.58 -> 0.08` on `seed=1`; `w7_h1_7a` hit a `step=0` lucky-`N523` lock). Use lazy 2-seed `min(s1, s2)` from a rotating seed pool in-loop, and validate with **`>= 5` unseen seeds** at freeze (never discard `s2/s3` `ipSAE`).
  - **No Seed-Ratchet Freeze (`W11-12`):** Track `cur_eval_seed_pair`; on every seed-epoch rotation, re-evaluate `cur_seqs` on the new `(s1, s2)` pair (`reason="seed_rotate_reeval"`) while tracking global `best_eval` separately (avoids `0/47` acceptance against stale lucky `cur_eval["J"]`).
  - **Temperature Scaled to `ΔJ_noise` (`W11-13`):** On `J ~ 0..+3` with `ΔJ_noise ~ 0.15–0.35`, NEVER use cold `T = 0.017–0.025` (`4.1%` freeze); anneal **`T_init = 0.25 -> T_final = 0.05`** (`exp`, `half_life=35`) for `15–25%` acceptance.
- [ ] **Normalized Losses & No Reward Hacks:**
  - Bound steric clash penalties to `O(1)` via log barrier (`w_trig*I(fb>0) + w_cap*min(1, log1p(fb)/log1p(scale))`, ceiling `<= 2.0` — unnormalized `ctld_clash` and uncapped linear `-0.15*fb` [`W11-03`] drove detachment reward-hacking `min2: 0.297->0.070`).
  - NEVER gate negative counter-screens on passing a positive score threshold (`0.78` selectivity-skip hack); evaluate/penalize off-states unconditionally.
  - NEVER polish diffusion noise (`ipTM < 0.45`); gate interface PAE (`ctld_comp_iface_pae <= 8.0 Å`).
- [ ] **Relax, Stereo & Clash Cutoff Integrity:**
  - Relax structures (`tmol` / `FastRelax`) immediately after prediction before hard filtering.
  - Scope raw AF3 (`raw_af3_mode=True`) C1 anomer checks to **root `R1` + binder-contacted (`< 4.5 Å`) sugars** (logging `peripheral_anomer_flips`, avoiding `0/34` false-zeros) and set `nd2_c1_lo = 1.10 Å` (`1.182–1.216 Å` raw AF3 compression on `step 16`/`119`). Because Cartesian `tmol` FastRelax cannot invert pre-existing peripheral AF3 `F/L/N` C1 chiral flips (`W11-15`), track **peripheral chiral flips separately** from core/contacted stereochemistry while enforcing strict `[1.35, 1.55] Å` `ND2–C1`, rings, and `clash22 == 0` post-FastRelax (`raw_af3_mode=False`).
  - Reserve `+1e6` nuclear veto strictly for true steric crushing (`min_dist < 1.50 Å`, `n_clash_185 >= 2`, `n_clash_220 >= 6`, broken bond `> 2.20 Å`, collapsed `Rg < 0.6*ref`), scoring `1–5` `[1.85, 2.20) Å` raw pairs smoothly (`w_sugar_clash*(0.25*c22 + 0.75*c185)`) so `clash22==1` never kills `fb=0` hits; never apply `3.0 Å` clash cutoffs to native `2.55 Å` H-bonds.
- [ ] **Un-Diluted Pairwise & Hinge-Free Scoring:**
  - Use **`d0_glycan = 4.0 Å`** strictly for ligand/glycan PAE blocks (avoiding `d0_protein(n<=27)=1.039 Å` floor crushing `ipsae_glycan_min` to `0.014–0.020`) while keeping `d0_protein(n_valid)` for protein–protein `ipSAE_min` (`PAE <= 10 Å`).
  - Use exact **`chain_pair_iptm[binder][target]`** instead of `chain_iptm` (`1/13` bug); score branched glycans by sub-epitope mean, not `max`.
  - Set **`w5_rmsd_core = 0.0`** for flexible-hinge glycan design (`Sushi4`-aligned `24.7–63.0 Å` hinge noise crushed acceptance to `2.5%`); enforce binder-aligned **`apo_vs_holo_ca_rmsd <= 1.5 Å`**.
- [ ] **In-Loop Apo Rigidity & MPNN Projection:** Enforce `apo` non-collapse (`apo_pLDDT >= 85`, `apo_ca_rmsd <= 1.5 Å`, `ss_frac >= 0.55`, `n_ss >= 3`, `rg_norm <= 2.70`). Disable bulk in-loop MPNN (**`mpnn_project_interval = 0`**, or hard `max_mutations <= 4` distal `rASA >= 0.35`, `>8 Å` from interface — `43–59 aa` jumps gave `0/8` accepted) and run surface-only `SolubleMPNN` polish post-MCMC (`--ligand_mpnn_use_atom_context 1`, `N:-2.5` sequon rescue, `0 Cys / 0 Pro / 0 sequon`); NEVER rank attenuation rungs by standalone `AF3 ipTM` (use `StaB-ddG` / `ThermoMPNN-D` / `tmol` concordance + AF3 pose `RMSD <= 1.5 Å`).

---

## Section 3 — Glycan & Glycoprotein Binder Physics + Orthogonal Stack

- [ ] **Always In-Context (Zero Detached Sugar Pockets):** NEVER design free-sugar pockets detached from the intact glycoprotein (`180–1,113` enzyme clashes and closed stem entrances upon grafting; drop shallow Rossmann clefts).
- [ ] **CCD + `bondedAtomPairs` Only:** Always encode N-glycans via official **CCD codes + explicit `bondedAtomPairs`** (never SMILES).
- [ ] **Semi-Rigid Sub-Epitope & Realistic `Kd_1`:** NEVER freeze all mobile `A3G3F` antennae or mobile `N(GAL)` tips; score **`top2_contacted_f_bur_gly`** on non-root sugars (`>= 0.60`), score **`CH–π` across ALL 12 sugars (`D..N`)** (`2–3` `Trp/Tyr` stacks at `3.5–4.5 Å`, favoring `W/Y` pocket sampling — single-branch `H/K/N` missed `D/F/K` `W11-14`), `6–10` donor–acceptor H-bonds, `0` buried unsatisfied sugar `–OH` groups, aiming for **`Kd_1 ~ 10–200 µM`** so cis-avidity drives nM capture.
- [ ] **Simultaneous Competition, `0 BUNS` & 4-Stage Orthogonal Stack:**
  - Counter-screen against aglycone bare (`full994_bare`), off-site (`N523_only`), AND simultaneous `full994_dual` (`N523+N624`, which killed Wave 9 `0/15` seeds) + ensemble neighboring-glycan conformational clouds (`ReGlyco` + `glycan_contacts_45 >= 8`).
  - Enforce **4-Stage Filtering** (`references/glycoform_master_playbook.md` Phase 5): **(1)** Static + ensemble glycan-cloud `0` clashes, **(2)** `FastRelax` + **`0` BUNS** (zero buried unsatisfied sugar/pocket polars), **(3)** **`100 ns` Apo + Holo explicit `gmx MD`** (open apo cavity + persistent glycan/water contacts), **(4)** **Off-Target Escape MD** (`bare` & decoy dissociation). Do NOT rely on `Boltz-2`, `BoltzGen`, or `RFD3`.

### Section 3B — Core Principles of Site-Specific N-Glycoform Binding (`8`-PDB Benchmark)
- **3 Core Pillars:** **(1) Anchor + Filter:** protein surface anchor supplies bulk `ΔG_bind`, glycan acts as chemical/steric filter; **(2) Overcome Desolvation & Entropy:** replace sugar `–OH` water shells with `2.7–3.0 Å` directional H-bonds while minimizing frozen glycosidic torsions; **(3) Convergent Chemistry, Not Conserved Folds:** place `CH–π` stacks, H-bond networks, and steric walls in exact 3D geometry.
- **6 GO & 5 NO-GO Rules:** Composite peptide + glycan epitope; parallel `CH–π` (`3.5–4.0 Å` pyranose, `3.2–4.7 Å` `C6`/`C8(NAc)` in `3U4E`/`4FQC`); `10–20` directional H-bonds (`Arg` buried salt bridge for sialic acid); shallow-to-medium groove (`40%` protein / `60%` glycan BSA split); negative steric-exclusion walls (`3SGK` vs `3SGJ` `1.13 Å` fucose clash); monovalent `Kd ~ 10–200 µM` + avidity. **NO** deep purely hydrophobic pockets, **NO** purely polar pockets lacking `CH–π`, **NO** burying whole branched N-glycan, **NO** 1:1 glycan-only site-specificity claims, **NO** ignoring ordered bridging waters.

### Section 3C — Tier-1 Metal/Covalent & Tier-2 Deep "Tip-Capping" Architectures
- **Metal-Free vs Single `Ca2+` vs Dual `Ca2+` Decision Rule:**
  - **YES to Single `Ca2+`:** Shallow `QPD`/cis-diol pocket on terminal galactose (`-3.5 to -5.5 kcal/mol`); highest wet-lab hit rate without standalone super-lectin cross-reactivity; pair with a detuned protein anchor (`-5 to -8 kcal/mol`) for low-nM AND-gate selectivity + built-in gentle EDTA elution. *De novo* `Ca2+` scaffolds (`0 Cys / 0 Pro`, **`apo -Ca2+ pLDDT >= 88`** for *E. coli* expression; Ni-IMAC + SUMO-His + Ulp1 is EDTA-free): purify/assay in **`20 mM HEPES/MOPS pH 7.4 + 150 mM NaCl + 0.5–2 mM CaCl2`** (**NO PBS/phosphate** [`Ca3(PO4)2` precipitates], **NO EDTA** / EDTA-free protease inhibitors, **NO Tris/glycerol** in sugar assays; run **1-tube LPS-free target `+ 2 mM CaCl2` check** first).
  - **HARD-NO to Dual `Ca2+`:** (`-7 to -10 kcal/mol` on a single sugar) turns the binder into a standalone super-lectin that cross-reacts with off-site glycans (e.g., `N523`) independently of the protein anchor and complicates *E. coli* apo folding.
  - **Parallel Metal-Free Insurance:** Always run Metal-Free tracks alongside Single `Ca2+` for EDTA/buffer-independent coverage and sialylated/capped glycan fallback (reversible boronate track also forbids **Tris/glycerol**).
- **Tier-2 *De Novo* 2–3 Sugar "Tip-Capping" Socket:** Rigid high-`Tm` scaffold + directed-evolution second-shell H-bond buttresses keep the deep polar cavity open in apo (`apo_pLDDT >= 88`, `apo_ca_rmsd <= 1.5 Å`, preventing inward collapse & trapped waters). Engulf ONLY a **`1–3` sugar terminal motif** ("socket over a plug"; `~0.5–1.0 kcal/mol` per frozen torsion; NEVER wrap `GlcNAc1–GlcNAc2` stem) and couple to a **detuned protein anchor** (`-5 to -8 kcal/mol`) to defeat the "Super-Lectin Trap."

---

## Section 4 — Heterobivalent AND-Gate Flow (`M1 -> M2`) & Sequence Hygiene

- [ ] **Inverted Sequential Flow (`M1 -> M2`):** Design and validate the scarce glycan binder (**`M1`**) FIRST on intact full-length protein (`full994`), then attach and tune the context-aware anchor (**`M2`**) SECOND with a **`4–6 Å`** glycan-flex cushion (`m2_ctld_c45 = 0`; avoids `56 Å` `M2`-first blind spans).
- [ ] **Anchor-Dominance Ceiling (`-5 to -8 kcal/mol`, NEVER `< -9 kcal/mol`):** Deliberately detune **`M2`** into **`Kd_2 ~ 0.5–5 µM`** (`ΔG_anchor = -5 to -8 kcal/mol`; anything stronger than `-9 kcal/mol` binds bare aglycone target alone) so cis-bivalent `M1 + M2` hits `5–50 nM` (`Glyco >> Bare` `Δ >= +0.10`). Do NOT gate attenuation rungs on `dual_prot_ipTM - bare_prot_ipTM`. Always include **`2–3` un-detuned (`R0`, full-strength `M2`) wet-lab positive controls** alongside detuned `R1/R2` AND-gate leads to benchmark fold/affinity geometry.
- [ ] **Wet-Lab Evolution & Assay Hygiene (Phase 6):** Use combinatorial multi-site maturation + **multi-decoy counter-selection** (bare + `Asn->Gln` + competing glycoforms) + **kinetic `k_off` chase**; enforce **`NO EDTA / NO PBS / EDTA-free protease inhibitors`** (`Ca2+` Tier-1 in `20 mM HEPES/MOPS pH 7.4 + 150 mM NaCl + 1–2 mM CaCl2`, `± 2 mM CaCl2` check) and **`NO Tris / NO Glycerol`** (sugar/boronate assays).
- [ ] **Sequence Hygiene & Tag Policy:**
  - Enforce **`0 Cys / 0 Pro / 0 N-X-S/T sequon`** on all *de novo* sequences and linkers; re-scan full sequence after every point mutation (`R27N` -> `N27-F28-T29` trap); segregate verified native waivers (`WT_LECTIN-Gal3C` `9` native Pros) strictly.
  - Ignore `His6` screening when downstream **cleavable SUMO-His** expression is planned (`N`/`Rigid`/`LE` tags brushed `apo` `tag_c = 39–52`; only test neutral C-term `GSGHHHHHH` / `His6` explicitly if shipping directly tagged).

---

## Section 5 — Fusion & Non-Canonical Domain-Insertion / CP Topologies + 5 AF3 Gates

- **No Dual Loop-Break Disconnection & NO Flexible `GS`-Linkers:** Breaking internal loops on BOTH domains with two linkers yields **two disconnected chains (`A` + `B`)**. Avoid floppy flexible `GS`-linkers between independent modules (entropic loss + off-site roaming); default to **Single-Domain Rigid Composite** or **Short/Rigid Dual-Tethered Domain Insertion**.
- **Topology Hierarchy (`0 Cys / 0 Pro / 0 sequon`, linker `< 15 aa`):**
  1. **Single-Domain Rigid Composite / Tier-1 Domain Insertion (`Host_1 – L1(5–10 aa) – Guest(d(N,C) <= 12 Å) – L2(5–10 aa) – Host_2`):** Preferred architecture reducing inter-domain hinge entropy and blocking `N523` cross-reach.
  2. **Short/Rigid Linear (`M2–L–M1` / `M1–L–M2`):** Valid only when aligned termini span `<= 6–10 aa` without `N523` swing (`15+ aa` banned).
  3. **Tier-2 Circular Permutation (`+ L_cp`):** Use only when native termini force `15+ aa` linkers or cause `apo` collapse.

### 5 Mandatory Fusion AF3 Gates (`>= 5` unseen seeds at freeze)
| Gate | Target / Complex | Hard Acceptance Criteria |
|---|---|---|
| **1. `apo` Monomer** | Fusion alone | `apo_pLDDT >= 85`, `apo_intra <= 10`, `apo_noncollapse_ok = 1` |
| **2. `apo 2x` Homodimer** | `2 ×` Fusion | **`homodimer_ipSAE < 0.30` AND `homodimer_ipTM < 0.25`** (domain-swap ban) |
| **3. `apo` Non-Occlusion** | Fusion alone | Both `M1` and `M2` binding faces remain solvent-exposed |
| **4. Intact `full994` Holo** | `full994_n624` | Simultaneous `M1` glycan + `M2` anchor engagement, `0` `2.2 Å` clashes |
| **5. Selectivity & Controls** | `bare`, `n523_only`, `dual` | `full994_bare` low (`Δ >= +0.10`), `sel_ok = 1` (`N624 > N523`), calibrated `M1-dead`/`M2-dead`/`double-null` |

---

## Section 6 — Pipeline, Scorer Verification, Gate B Audit & Checkpoint Hygiene

- [ ] **Pre-Launch Scorer & Audit Verification:**
  - Verify mode-specific residue/chain mappings: explicit mature-chain offset (`-25 aa` `P28175 N624 = resi 599` in `994-aa`, `resi 51` in `549..632`), `n523_only` vs `n624` chain selectors (`score_full994_holo_geometry` silently zeroed unknown modes), multi-chain `TER` PDB splits, and `argon_audit.py` track whitelists / `control_type` / 2-domain `rg_norm` / `n_cand == 0` guard.
  - Calibrate AF3 negative controls cleanly: never use single-point MSA-overridden mutations (`Gal3C-R186S` -> use `7A_ctl` with `7` homolog cols masked to `'-'`, `templates=[]`) or single-patch `R5_ctl` drifting onto backside/CTLD (`0.46–0.49` `ASSAY_INVALID`); verify `-ctl` scores `< 0.35` across ALL domains.
- [ ] **Zero-Leakage MSA:** Always clear `pairedMsa=""` on *de novo* or chimeric templates (`13,487`-row cross-species `pairedMsa` pulled onto Factor C); pad natural domain MSAs (`Gal3C`) with `'-'` across linker/partner spans.
- [ ] **Compute, Audit & Write-Through Hygiene:**
  - Check `nvidia-smi` + `1536`-token VRAM (`del runner; gc.collect()` before `full994`); write scripts to repo before launching (`setsid nohup`).
  - Never rely on `colab drivemount` for unattended overnight runs (`drivemount` requires interactive human browser OAuth); stage headless runs on local workstation GPU or non-interactive weight sources.
  - Spawn heavy specialists (`Neon`/`Argon`/`Platinum`/`Carbon`/`Silicon`) ONLY in Plan Mode with `Model="inherit"` (`Model="flash"` for `Hydrogen`/`Helium`).
  - Run `argon_audit.py --check-round` after every small round; flush `docs/HANDOFF.md` (`<= 80` lines) + `logs/audit_*.json` + local `git commit` at every launch and completion.

### Pre-Flight Scorer & Control Calibration Matrix
| Check / Role | Required Implementation | Known Failure Caught |
|---|---|---|
| **M2 / M1 Pairwise `ipTM`** | `chain_pair_iptm[binder][target]` + sub-epitope glycan mean | `chain_iptm[1]` `1/13` dilution (`n624_wave10_dryrun.py:1304`) |
| **Glycan `n523_only` Selector** | Explicit `score_full994_n523_only_geometry` remap (`C..N -> N523`) | `score_full994_holo_geometry` `else:` zeroed `N523` & `N624` |
| **Holo Clash Cutoff** | `< 2.2 Å` on native holo AF3; exclude flex loop `630..669` on `full_bare` | `3.0 Å` flagged `2.55 Å` H-bonds (`11–18` false clashes) |
| **Lectin `-ctl` (AF3)** | `7A_ctl` + 7 homolog MSA cols masked `'-'` + `templates=[]` | `R186S` single-point MSA override (`0.89` `ASSAY_INVALID`) |
| **De Novo `-ctl` (AF3)** | Multi-patch pocket+backside ablation (`r5_ctl`), `ipTM < 0.35` all domains | Single-patch `r5_ctl` drifted to `CTLD`/`Sushi4` (`0.46–0.49`) |
| **Double-Null Fusion `-ctl`** | Gate on `dual_iptm < 0.35` & `dual_engagement_ok == 0` | Random box overlaps (`16` contacts at `ipTM=0.06`) tripped `ASSAY_INVALID` |
| **Argon Round Gate** | `min_pass_count > 0` enforced even when `n_cand == 0`; track whitelist check | Empty promoted TSV exited `0`; `FUSION_DUAL_EVOLVED` misclassified |

### Approved vs. Retired Tool Stack (Verified Decisions)
| Role | Approved Stack | Retired / Restricted (Why) |
|---|---|---|
| **Backbone Generation** | `RFD4-Proteina v0.0.3` (`real_seq`, `~metrics`, ignore `ppi.pass`) · `Proteina-Complexa` (M1 ligands) | **`RFD3`** (unfolded `Wave 3` `7.84–19.96 Å`) · **`BoltzGen`** (YAML crashes) |
| **Sequence Design** | `SolubleMPNN` (protein anchors) · `LigandMPNN` (`--ligand_mpnn_use_atom_context 1`, glyco) | Unmodified `rfd4_raw` (`0/71` intact) · `Track S2` pocket-strip w/o atom context |
| **Refold & Evolution** | Local `AF3 v3.0.1` · Hot-JAX `af3_hall` (`5.3×` vs `chai_hall`, normalized losses) | **`Boltz-2`** (`0.64–0.95` FPs) · `chai_hall` primary (`5.3×` slower) |
| **Attenuation & Physics** | `StaB-ddG` + `ThermoMPNN-D` + `tmol 0.2.0` + `ReGlyco` + `100 ns gmx MD` | Standalone `AF3 ipTM` attenuation ranking (`ρ ≈ -0.02` vs `K_d`) |

---

## Section 7 — Phase-0 Pre-Launch Quick Router
Before executing any stage below, confirm the corresponding sections are satisfied:
1. **New Target / Crop Definition:** Sections `1` + `6` (Boundary/Disulfide audit -> Cut-Scar Gate -> Step-0 apo rigidity `RMSD <= 2.0–2.5 Å`).
2. **De Novo `AF3H` / RFD4 / MPNN Run:** Sections `2` + `3` + `6` (In-context intact glycan -> `0 Cys/0 Pro/0 sequon` -> `pairedMsa=""` -> multi-seed `min(s1, s2)` -> `tmol` relax before hard filter).
3. **Heterobivalent Fusion & Attenuation:** Sections `4` + `5` + `6` (`M1 -> M2` -> `Kd_2` `0.5–5 µM` via `StaB-ddG/ThermoMPNN-D/tmol` -> Tier-1 Domain Insertion/CP or `<15 aa` linear -> all 5 AF3 gates incl. `apo 2x homodimer`).
4. **Promotion / Wet-Lab Freeze:** Sections `3` + `5` + `6` (`>= 5` unseen seeds -> `tmol + ReGlyco + 100 ns gmx MD` -> `argon_audit.py --check-round` `exit 0` -> `HANDOFF.md` + local `git commit`).

---

## Section 8 — References & Incident Ledger Index
- **Canonical 6-Phase Blueprint:** [`references/glycoform_master_playbook.md`](references/glycoform_master_playbook.md) (Phases 1–6, `Ca2+`/boronate Tier-1 vs tip-capping Tier-2, `-5 to -8 kcal/mol` ceiling, `0 BUNS` + 4-stage explicit MD, wet-lab `k_off` & buffer rules).
- **Chronological Incident Ledger (`54` incidents):** [`references/incident_ledger.md`](references/incident_ledger.md) (Eras 1–6: Stage 1 `v1–v4 + histag`, `MC1` + Overnight `Waves 1–5`, `Waves 3–9` + Dual Competition, `Wave 10` Phase 1/Colab/Recovery/`DE-M1A`/Fusions/`full994`/Polish, and `Wave 11` CTLD Forensics/Phase 2/2.1/Colab Option C/Governance).
