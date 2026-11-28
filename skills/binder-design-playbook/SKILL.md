---
name: binder-design-playbook
description: Living master playbook for protein, glycan, and heterobivalent AND-gate binder design; invoke BEFORE target cropping, AF3/AF3H/BindCraft/RFdiffusion/MPNN setup, scoring/validation, fusion/linker topology design, or failure post-mortems.
---

# Global Binder Design Playbook & Living Lessons

## Living Playbook Update Rule (MANDATORY)
Whenever **ANY** new workflow flaw, scoring bug, AF3/diffusion artifact, or biophysical mistake is discovered in any binder project:
1. **IMMEDIATELY** append a dated row to **Section 7 (Living Incident Ledger)** below.
2. Add or refine the corresponding guardrail in **Sections 1–6**.
3. Run `gemini-sync` so both `linuxbox` and `Mac` stay synchronized (never store API keys, `.env` values, or private hostnames/PII).

---

## Section 1 — Target Cropping & Hydrophobic Cut-Scar Gate
1. **Pre-Crop Boundary Audit:** Compare every candidate crop against the intact full-length structure, computing `< 5 Å` inter-domain contacts across cut boundaries and per-residue `ΔHydrophobic_SASA`.
2. **Hard Cut-Scar Ban:** Flag any newly exposed buried patch with **`>= 3` newly exposed buried hydrophobic residues OR `ΔHydrophobic_SASA > 250 Å²`**.
   - NEVER use a raw cut domain with an unmitigated hydrophobic scar as an AF3, BindCraft, RFdiffusion, or `AF3H` target.
3. **3 Approved Mitigations (must pick one before GPU launch):**
   - **(a) Clean Linker Crop + CPU Intact Steric Shell:** Crop strictly at natural inter-domain linkers (`ΔHydrophobic_SASA ≈ 0 Å²`, e.g., isolated `Sushi4 + N624`) AND enforce whole-target steric exclusion via a CPU `full_bare` clash shell (excluding verified disordered loops from rigid-apo clash).
   - **(b) Retain Natural Capping Domain:** Keep the natural partner domain burying the cut face (`0` newly exposed hydrophobic cut faces; verify Fold RMSD `<= 1.5 Å`).
   - **(c) Intact Full-Length Target:** Design and validate directly on the intact full-length protein (`full994`).
4. **Mandatory Off-Target Drift Forensic Protocol (NEVER infer `REQUIRE_ALL_BETA=1` from cropped-target drift):**
   - Map drifted binder contacts directly onto cut-exposed boundary residues (`< 5 Å` to excised domains).
   - Run inert/dead negative controls (`r5_ctl`, `GB1`) on the **exact same crop** to detect AF3 concave vacuum-packing.
   - Inspect target MSA depth (`median`/`min`) and template coverage on the off-target domain.
   - Re-validate on the intact full-length target and score with orthogonal `tmol 0.2.0` energy before blaming any fold class.

---

## Section 2 — AF3 / `AF3H` Anti-Overfitting & Scoring Integrity
- **Multi-Seed Anti-Overfitting:**
  - Never accept single-seed hallucination/MCMC (`B2_ntf2_04_full` collapsed `0.58 -> 0.08` on unseen `seed=1`).
  - Use lazy 2-seed `min(s1, s2)` with a rotating seed pool in-loop, and validate with **`>= 5` unseen seeds** at promotion.
- **Stereo & Clash Integrity:**
  - Distinguish unrelaxed AF3 `glyco_stereo_ok = 0` false zeros (pre-relax `NAG C1–ND2 > 2.80 Å`) from true stereo/geometry hacks.
  - Always hard-reject `< 2.2 Å` heavy-atom clashes, broken glycosidic bonds, or collapsed glycan `Rg`.
- **Un-Diluted Pairwise Scoring:**
  - Use Dunbrack **`ipSAE_min` (`PAE <= 10 Å`)** and exact **`chain_pair_iptm[binder][target]`** instead of length- or chain-count-diluted `chain_iptm` (`1/13` glycan dilution bug).
  - Score branched glycans by **sub-epitope mean** rather than `max` over sugar chains.
- **In-Loop Apo Rigidity & MPNN Projection:**
  - Enforce `apo` monomer non-collapse (`apo_pLDDT >= 85`, `apo_ca_rmsd <= 1.5 Å`, `ss_frac >= 0.55`, `n_ss >= 3`, `rg_norm <= 2.70`).
  - Run periodic `SolubleMPNN`/`LigandMPNN` non-interface sequence projection (`0 Cys / 0 Pro / 0 sequon`).
  - Never rank attenuation mutations by standalone `AF3 ipTM` (use `StaB-ddG`/`ThermoMPNN-D`/`tmol` concordance).

---

## Section 3 — Glycan & Glycoprotein Binder Physics
- **Always In-Context (No Detached Free-Sugar Pockets):** Never design free-sugar pockets detached from the intact glycoprotein (`180–1,113` steric clashes and stem collisions upon grafting).
- **CCD + `bondedAtomPairs` Only:** Always encode N-glycans via official **CCD codes + explicit `bondedAtomPairs`** (never SMILES).
- **Semi-Rigid Sub-Epitope Targeting:**
  - Never freeze all mobile antennae of complex branched glycans (`A3G3F`).
  - Target a semi-rigid 2–4 sugar sub-epitope (`f_bur_gly >= 0.60`, `2–3` Trp/Tyr CH–π stacks at `3.5–4.5 Å`, `6–10` H-bonds, `0` buried unsatisfied sugar `–OH` groups).
  - Aim for realistic monomeric glycan affinity **`Kd_1 ~ 10–200 µM`** (let cis-avidity drive nanomolar potency).
- **Counter-States & Orthogonal Stack:**
  - Screen against aglycone bare target (`full994_bare`) AND off-target glycosites (`N523_only` / `full994_dual`).
  - Orthogonal validation stack = **`tmol 0.2.0` + `ReGlyco` + `100 ns` explicit-solvent `gmx MD`** (do NOT rely on `Boltz-2` / `BoltzGen`).

---

## Section 4 — Heterobivalent AND-Gate Flow & Sequence Hygiene
- **Inverted Sequential Flow (`M1 -> M2`):**
  - Design and validate the scarce/hard glycan binder (**`M1`**) FIRST on intact full-length enzyme.
  - Attach and tune the context-aware protein anchor (**`M2`**) SECOND with a **`4–6 Å`** glycan-flex cushion (`m2_ctld_c45 = 0`).
- **Anchor-Dominance Selectivity Trap:**
  - Deliberately detune **`M2`** to weak-to-moderate affinity (**`Kd_2 ~ 0.5–5 µM`**) so bare aglycone target remains unbound while cis-bivalent `M1 + M2` achieves `5–50 nM` (`Glyco >> Bare` `Δ >= +0.10`).
- **Sequence Hygiene & Tag Policy:**
  - Enforce **`0 Cys / 0 Pro / 0 N-X-S/T sequon`** on all *de novo* sequences (log explicit native-template waivers, e.g., `Gal3C` 9 native Pros, only when verified).
  - Ignore `His6` tag screening when downstream **cleavable SUMO-His** expression is planned (un-cleaved tags brush `apo` domains).

---

## Section 5 — Fusion & Non-Canonical Loop-Break / Domain-Insertion Topologies
- **No Dual Loop-Break Disconnection:** Breaking internal loops on BOTH domains with two linkers creates **two disconnected polypeptide chains** (`A` + `B`).
- **Tier-1 Domain Insertion:** `Host_1 – L1(5–10 aa) – Guest(even-helix/globular, d(N,C) <= 12 Å) – L2(5–10 aa) – Host_2`.
- **Tier-2 Circular Permutation (`+ L_cp`):** Use only if native termini geometry forces long `15+ aa` linkers; prefer flexible linkers when bridging flexible glycans.
- **5 Mandatory Fusion AF3 Gates (`>= 5` unseen seeds at freeze):**
  1. `apo` monomer fold integrity (`apo_pLDDT >= 85`, `apo_intra <= 10`, `apo_noncollapse_ok = 1`).
  2. **`apo 2x` homodimer domain-swap check (`homodimer_ipSAE < 0.30`, `homodimer_ipTM < 0.25`)**.
  3. `apo` non-self-occlusion (`M1`/`M2` binding faces solvent-exposed).
  4. Intact `full994` holo dual engagement (`M1` at target glycan + `M2` at anchor pocket, `0` `2.2 Å` clashes).
  5. Intact `bare` + decoy-glycan selectivity (`full994_bare` low, `N523_only` / `dual` `sel_ok = 1`) + calibrated `M1-dead`/`M2-dead`/`double-null` controls.

---

## Section 6 — Pipeline, Scoring & Gate B Hygiene
- **Pre-Launch Scorer & Audit Check:** Verify mode-specific geometry mappings (explicit mature-chain offset, e.g., `-25 aa` `P28175 N624 = resi 599`; `n523_only` vs `n624` selectors) and `argon_audit.py` track whitelists BEFORE GPU launch.
- **Zero-Leakage MSA:** Always clear `pairedMsa=""` on *de novo* or chimeric templates (`13,487`-row cross-species `pairedMsa` pulls onto endogenous receptors).
- **VRAM & Write-Through Checkpoints:** Verify `full994`/1536-token VRAM + GPU coexistence (`nvidia-smi`), run `argon_audit.py --check-round` after every small round, and flush `docs/HANDOFF.md` + local `git commit` at every launch and completion.

---

## Section 7 — Living Incident Ledger

| Date | Wave / Context | Failure Mode / Bug | Root Cause & Quantitative Impact | Permanent Fix / Rule Added |
| --- | --- | --- | --- | --- |
| `2026-11-20` | Stage 1 `v1` (`Sushi4 574–636`) | Whole-enzyme grafting collision | `574–636` crop + boundary hotspots `574,575` omitted `565–573` neck; **`95.9%`** collided on intact target | Moved to `arm2` context (`436–650`); `14x` higher intact cleanliness (Sec 1) |
| `2026-11-26` | Stage 2 `Waves 1–9` | Free-sugar pocket clashes + `Boltz-2` false negatives | Detached glycan designs clashed **`180–1,113`** atoms on enzyme; `Boltz-2` mis-scored glycans | In-context intact design + CCD/`bondedAtomPairs` + `tmol`/`ReGlyco`/`gmx` stack (Sec 3) |
| `2026-11-27` | Stage 2 `Recovery Dry Run #1` | Single-seed overfit (`B2_ntf2_04_full`), `glyco_stereo_ok=0`, `chain_iptm` dilution, `M2` `411..726` cut scar | `seed=23` `0.58 -> seed=1` `0.08`; `chain_iptm[1]` `1/13` bug; `<411` cut exposed **21 buried CTLD res (`7` hyd, MSA `med=51/min=26`)**, trapping **`82%`** beta, **`89%`** helical (`073_sol6`), **`91%`** `r5_ctl` -> false `REQUIRE_ALL_BETA=1` (`0/70` Wave 3) | Multi-seed rotating `AF3H`, exact `chain_pair_iptm`, retire `411..726` & `REQUIRE_ALL_BETA=1`, add Cut-Scar Gate (Sec 1–2) |
| `2026-11-28` | Stage 2 `Wave 10` Fusions | `M2`-first blind span, anchor dominance (`052` bare `0.38`), `n523_only` gap, `His6` brushing, `homodimer_ipTM` | `M2`-first + `15+ aa` linkers collapsed/clashed; un-attenuated `M2` bound bare enzyme; un-cleaved `His6` brushed `apo` (`tag_c=39–52`); missing `N523` selector & `homodimer` gate | Inverted `M1->M2` (`Kd_2` `0.5–5 µM` + `4–6 Å` cushion), `0` `His6` screening (cleavable SUMO-His), 5 AF3 gates incl. `apo 2x` dimer check (Sec 4–6) |
