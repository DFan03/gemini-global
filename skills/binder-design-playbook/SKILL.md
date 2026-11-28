---
name: binder-design-playbook
description: Living master playbook for protein, glycan, and heterobivalent AND-gate binder design; invoke BEFORE target cropping, AF3/AF3H/BindCraft/RFdiffusion/MPNN setup, scoring/validation, fusion/linker topology design, or failure post-mortems.
---

# Global Binder Design Playbook & Living Lessons

## Living Playbook Update Rule (MANDATORY)
Whenever **ANY** new workflow flaw, scoring bug, AF3/diffusion artifact, or biophysical mistake is discovered in any binder project:
1. **IMMEDIATELY** append a dated row to [`references/incident_ledger.md`](references/incident_ledger.md) with quantitative evidence, root cause, and permanent fix.
2. Add or refine the corresponding hard gate in **Sections 1–6** below.
3. After `Argon` review, run `gemini-sync` so `linuxbox` and `Mac` stay synchronized (ZERO API keys, OAuth tokens, MS occupancy data, internal IPs/hostnames, or PII).

---

## Section 1 — Target Cropping, Cut-Scar Gate & Drift Forensics
1. **Pre-Crop Boundary & Disulfide Audit:** Compare every candidate crop against the intact full-length structure:
   - Compute `< 5 Å` inter-domain contacts across cut boundaries and per-residue `ΔHydrophobic_SASA`.
   - Verify **all disulfides (`SG–SG < 3.0 Å`) are intact (`0` unpaired Cys)** (e.g., cut Factor C `Sushi5` before `C727–C860` at `726`).
   - Run a `30–60 s` **Step-0 apo AF3 rigidity gate** before diffusion (`RMSD <= 2.0–2.5 Å`) — NEVER AF3-template a hinged interdomain interface (`LCCL<->Sushi4` `15.30 Å` hinge).
2. **Hard Hydrophobic Cut-Scar Ban:** Flag any newly exposed buried patch with **`>= 3` newly exposed buried hydrophobic residues OR `ΔHydrophobic_SASA > 250 Å²`**.
   - NEVER use a raw cut domain with an unmitigated hydrophobic scar as an AF3, BindCraft, RFdiffusion, or `AF3H` target.
   - Check Shrake-Rupley SASA & `%` hydrophobic surface on candidate anchor patches (`>= 1,100 Å²` BSA capacity; polar-only `0.5%` hyd `Cavity 1` caps BSA at `1,068 Å²`).
3. **3 Approved Crop Mitigations (pick one before GPU launch):**
   - **(a) Clean Linker Crop + CPU Intact Steric Shell:** Crop strictly at natural inter-domain linkers (`ΔHydrophobic_SASA ≈ 0 Å²`, e.g., `Sushi4 + N624`) AND enforce whole-target steric exclusion via a CPU `full_bare` clash shell (excluding verified disordered loops like `630..669` [`pLDDT 35–58`] from rigid-apo clash). Include all `12` glycan sugars & `0` omitted walls inside `R_void <= 28 Å` (retire `inert_ser` OOD walls; use `real_seq`).
   - **(b) Retain Natural Capping Domain:** Keep the natural partner burying the cut face (`0` newly exposed hydrophobic scars; fold `RMSD <= 1.5 Å`).
   - **(c) Intact Full-Length Target:** Design and validate directly on the intact full-length protein (`full994`).
4. **Mandatory Off-Target Drift Forensic Protocol (NEVER infer fold bans like `REQUIRE_ALL_BETA=1` from cropped drift):**
   - Map drifted contacts onto cut-exposed boundary residues (`< 5 Å` to excised domains; `<411` cut exposed `21` buried CTLD residues/`7` hyd).
   - Run inert/dead controls (`r5_ctl`, `GB1`) on the **exact same crop** (`91%` `r5_ctl` CTLD drift exposed AF3 vacuum-packing).
   - Audit target MSA depth (`med`/`min`) and re-validate on intact full-length protein + orthogonal `tmol 0.2.0` (`-7.12 REU` confirmed true pocket vs drift; retract false charge hypotheses).

---

## Section 2 — AF3 / `AF3H` Anti-Overfitting, Projection & Scoring Integrity
- **Multi-Seed Anti-Overfitting:** Never accept single-seed MCMC/hallucination (`B2_ntf2_04_full` collapsed `0.58 -> 0.08` on `seed=1`; `w7_h1_7a` hit a `step=0` lucky-`N523` lock). Use lazy 2-seed `min(s1, s2)` from a rotating seed pool in-loop, and validate with **`>= 5` unseen seeds** at freeze (never discard `s2/s3` `ipSAE`).
- **Normalized Losses & No Reward Hacks:**
  - Normalize clash/steric penalties to `O(1)` (`min(cl/40, 2.5)` — unnormalized `ctld_clash` swamped `ipTM` `100–1000×`).
  - Never gate negative counter-screens on passing a positive score threshold (`0.78` skip bug); evaluate/penalize selectivity unconditionally.
  - Never polish diffusion noise (`ipTM < 0.45` seeds); gate interface PAE (`ctld_comp_iface_pae <= 8.0 Å`).
- **Stereo, Relax & Cutoff Integrity:**
  - Relax structures (`tmol` / `FastRelax`) immediately after prediction before hard filtering.
  - Distinguish raw AF3 `REC=3` `glyco_stereo_ok=0` false zeros (`NAG C1–ND2 > 2.80 Å`) from true crushed-sugar hacks, and always hard-reject `< 2.2 Å` holo heavy-atom clashes (`3.0 Å` flags native `2.55 Å` H-bonds), broken glycosidic bonds, or collapsed glycan `Rg`.
- **Un-Diluted Pairwise Scoring:** Use Dunbrack **`ipSAE_min` (`PAE <= 10 Å`)** and exact **`chain_pair_iptm[binder][target]`** instead of `chain_iptm` (`1/13` glycan dilution bug). Score branched glycans by **sub-epitope mean**, not `max`.
- **In-Loop Apo Rigidity & MPNN Projection:** Enforce `apo` monomer non-collapse (`apo_pLDDT >= 85`, `apo_ca_rmsd <= 1.5 Å`, `ss_frac >= 0.55`, `n_ss >= 3`, `rg_norm <= 2.70`), run periodic `SolubleMPNN`/`LigandMPNN` projection (`--ligand_mpnn_use_atom_context 1`, `N:-2.5` sequon rescue, `0 Cys/0 Pro/0 sequon`), and never rank attenuation mutations by standalone `AF3 ipTM` (use `StaB-ddG`/`ThermoMPNN-D`/`tmol` concordance + AF3 pose `RMSD <= 1.5 Å`).

---

## Section 3 — Glycan & Glycoprotein Binder Physics + Orthogonal Stack
- **Always In-Context (Zero Detached Sugar Pockets):** Never design free-sugar pockets detached from the intact glycoprotein (`180–1,113` enzyme clashes and closed stem entrances upon grafting; drop shallow Rossmann clefts).
- **CCD + `bondedAtomPairs` Only:** Always encode N-glycans with official **CCD codes + explicit `bondedAtomPairs`** (never SMILES).
- **Semi-Rigid Sub-Epitope & Realistic `Kd_1`:** Never try to freeze all mobile `A3G3F` antennae; target a semi-rigid `2–4` sugar sub-epitope (`f_bur_gly >= 0.60`, `2–3` `Trp/Tyr` `CH–π` stacks at `3.5–4.5 Å`, `6–10` donor–acceptor H-bonds, `0` buried unsatisfied sugar `–OH` groups), aiming for **`Kd_1 ~ 10–200 µM`** so cis-avidity drives nM capture.
- **Simultaneous Competition & Orthogonal Stack:** Screen against aglycone bare (`full994_bare`), off-site (`N523_only`), AND simultaneous `full994_dual` (`N523+N624`, which killed Wave 9 `0/15` seeds). Pair `ReGlyco` with `glycan_contacts_45 >= 8`. Orthogonal stack = **`tmol 0.2.0` + `ReGlyco` + `100 ns` explicit-solvent `gmx MD`** (do NOT use `Boltz-2`, `BoltzGen`, or `RFD3`).

---

## Section 4 — Heterobivalent AND-Gate Flow (`M1 -> M2`) & Sequence Hygiene
- **Inverted Sequential Flow (`M1 -> M2`):** Design and validate the scarce glycan binder (**`M1`**) FIRST on intact full-length protein (`full994`), then attach and tune the context-aware protein anchor (**`M2`**) SECOND with a **`4–6 Å`** glycan-flex cushion (`m2_ctld_c45 = 0`; avoids `56 Å` `M2`-first blind spans).
- **Anchor-Dominance Selectivity Trap:** Deliberately detune **`M2`** to weak-to-moderate affinity (**`Kd_2 ~ 0.5–5 µM`**) so bare target washes off while cis-bivalent `M1 + M2` binds at `5–50 nM` (`Glyco >> Bare` `Δ >= +0.10`). Do not gate `M2` attenuation on `dual_prot_ipTM - bare_prot_ipTM`.
- **Sequence Hygiene & Tag Policy:**
  - Enforce **`0 Cys / 0 Pro / 0 N-X-S/T sequon`** on all *de novo* sequences and linkers (check full sequence after every point mutation, e.g., `R27N` -> `NFT` trap; segregate verified native waivers like `WT_LECTIN-Gal3C` `9` native Pros strictly).
  - Ignore `His6` tag screening when downstream **cleavable SUMO-His** expression is planned (`N`/`Rigid`/`LE` tags brushed `apo` `tag_c = 39–52`; only test neutral C-term `GSGHHHHHH` / `His6` explicitly when shipping directly tagged constructs).

---

## Section 5 — Fusion & Non-Canonical Domain-Insertion / CP Topologies + 5 AF3 Gates
- **No Dual Loop-Break Disconnection:** Breaking internal loops on BOTH domains with two linkers produces **two disconnected chains** (`A` + `B`).
- **Topology Hierarchy (`0 Cys / 0 Pro / 0 sequon`, linker `< 15 aa`):**
  - **Linear (`M2–L–M1` / `M1–L–M2`):** Valid when aligned termini require `<= 6–10 aa` (`DSASSS`/`GSASNG`) without `N523` cross-reach (`15+ aa` banned).
  - **Tier-1 Domain Insertion (`Host_1 – L1(5–10 aa) – Guest(d(N,C) <= 12 Å) – L2(5–10 aa) – Host_2`):** Preferred when inserting `M2` into a surface-exposed `M1` loop reduces hinge entropy and prevents `N523` swing.
  - **Tier-2 Circular Permutation (`+ L_cp`):** Use only when native termini force `15+ aa` linkers or cause `apo` collapse.
- **5 Mandatory Fusion AF3 Gates (`>= 5` unseen seeds at freeze):**
  1. `apo` monomer fold integrity (`apo_pLDDT >= 85`, `apo_intra <= 10`, `apo_noncollapse_ok = 1`).
  2. **`apo 2x` homodimer domain-swap check (`homodimer_ipSAE < 0.30`, `homodimer_ipTM < 0.25`)**.
  3. `apo` non-self-occlusion (`M1`/`M2` binding faces solvent-exposed).
  4. Intact `full994` holo dual engagement (`M1` at target glycan + `M2` at anchor pocket, `0` `2.2 Å` clashes).
  5. Intact `bare` + decoy-glycan selectivity (`full994_bare` low, `N523_only` / `dual` `sel_ok = 1`) + calibrated `M1-dead` / `M2-dead` / `double-null` controls (`double_null` gated on `ipTM < 0.35`, not random box contacts).

---

## Section 6 — Pipeline, Scorer Verification, Gate B Audit & Checkpoint Hygiene
- **Pre-Launch Scorer & Audit Verification:**
  - Verify mode-specific residue/chain mappings before GPU launch: explicit mature-chain offset (`-25 aa` `P28175 N624 = resi 599` in `994-aa`, `resi 51` in `549..632`), `n523_only` vs `n624` chain selectors (`score_full994_holo_geometry` silently zeroed unknown modes), multi-chain `TER` PDB splits, and `argon_audit.py` track whitelists / `control_type` / `rg_norm` 2-domain dumbbell logic / `n_cand == 0` guard.
  - Calibrate AF3 negative controls cleanly: never use single-point MSA-overridden mutations (`Gal3C-R186S` -> use `7A_ctl` with `7` homolog columns masked to `'-'`, `templates=[]`) or single-patch `R5_ctl` that drifts onto backside/CTLD (`0.46–0.49` `ASSAY_INVALID`); verify `-ctl` scores `< 0.35` across ALL domains.
- **Zero-Leakage MSA:** Always clear `pairedMsa=""` on *de novo* or chimeric templates (`13,487`-row cross-species `pairedMsa` caused artificial Factor C pull); pad natural domain MSAs (`Gal3C`) with `'-'` across linker/partner spans.
- **Compute, Audit & Write-Through Hygiene:**
  - Verify `nvidia-smi` + `1536`-token VRAM (`del runner; gc.collect()` before `full994`); use `Plan-Mode Model="inherit"` for `Neon`/`Argon`/`Platinum`/`Carbon`/`Silicon` (`Model="flash"` for `Hydrogen`/`Helium`); write scripts to repo before launching; never run `argon_audit.py` skips (`--check-round` after every small round); flush `docs/HANDOFF.md` (`<= 80` lines) + `logs/audit_*.json` + local `git commit` at every launch and completion.

---

## Section 7 — Incident Ledger Index
All **37** documented historical incidents (spanning **Era 1** Stage 1 `v1–v4 + histag`, **Era 2** `MC1` + Overnight `Waves 1–5`, **Era 3** `Waves 3–9` + Dual Competition, **Era 4** `Wave 10` Phase 1 + Colab `M2` + Recovery #1 + `M2` Recovery, **Era 5** `DE-M1A` + Fusions + Intact `full994` + Polish, and **Era 6** Freeze + `CTLD` Forensics + `Wave 11` + Governance) are archived in [`references/incident_ledger.md`](references/incident_ledger.md).
