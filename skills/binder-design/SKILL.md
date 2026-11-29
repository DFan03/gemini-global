---
name: binder-design
description: >-
  Root binder-design playbook and safety gate; always load and execute FIRST before
  any protein binder design, target cropping, AF3/AF3H/RFD4/MPNN/Colab pipeline setup,
  scoring/validation, or failure post-mortem, then route to child skills as needed.
---

# Binder Design Root Playbook (Universal Rules & Router)

**Mandatory Activation Order:** Load this root skill **FIRST** on every binder project, then load applicable child skills below. Keep zero duplication between root and child skills.

## Skill Hierarchy Router
| Task Domain | Child Skill to Load Next | Path |
|---|---|---|
| **Cooperative AND-Gate / Heterobivalent / Multi-Domain Fusions & Attenuation** | `binder-design-multivalent` | `~/.gemini/skills/binder-design-multivalent/SKILL.md` |
| **Glycan & Site-Specific N-Glycoform Binders (Metal-Free & Single `Ca2+`)** | `binder-design-glyco` | `~/.gemini/skills/binder-design-glyco/SKILL.md` |
| *(Extensible: future peptide/IDR, enzyme/allosteric, or antibody skills register here as sibling 1-level `~/.gemini/skills/binder-design-<domain>/SKILL.md` directories.)* | | |

---

## 1. Target Preparation & Cut-Scar Hard Gates
- [ ] **Boundary & Disulfide Integrity:** Audit `< 5 Å` inter-domain contacts across every cut boundary and per-residue `ΔHydrophobic_SASA`. Verify **0 unpaired Cys (`SG–SG < 3.0 Å`)** before cropping (e.g., cut before interdomain disulfides like `C727–C860`).
- [ ] **Hard Cut-Scar Ban:** NEVER use a raw cut domain exposing **`>= 3` buried hydrophobic residues OR `ΔHydrophobic_SASA > 250 Å²`** as an AF3/RFD4/`AF3H` target. Pick 1 of 3 mitigations before GPU launch: **(a)** clean linker crop + CPU `FullBareStericMap` shell (excluding verified disordered loops, e.g., `pLDDT < 60`), **(b)** retain natural capping partner (`RMSD <= 1.5 Å`), or **(c)** intact full-length target.
- [ ] **Step-0 Apo Rigidity & Seed Pre-Screen (`30 s – 2 min`):** Run apo AF3 on any multi-domain crop before diffusion (`RMSD <= 2.0–2.5 Å`; NEVER template a hinged interface). Screen all starting seeds against `FullBareStericMap` + a `2-min` 2-seed Step-0 AF3 pre-screen before `120`-step `AF3H`; use `real_seq` walls (never `inert_ser`), audit Shrake-Rupley SASA (`>= 1,100 Å²` capacity), and include `0` omitted walls inside `R_void <= 28 Å`.
- [ ] **Off-Target Drift Forensic Protocol:** NEVER infer fold-class bans (`REQUIRE_ALL_BETA=1`) from cropped-target drift until you: (1) map contacts onto cut-exposed scars, (2) test inert `-ctl` (`r5_ctl`, `GB1`) on the **exact same crop** (`91%` drift proved AF3 vacuum-packing), (3) check target MSA depth, and (4) validate on intact full-length target + `tmol 0.2.0` energy.

## 2. Oracle, Scoring & Anti-Overfitting Integrity
- [ ] **Multi-Seed Anti-Overfitting & MCMC Calibration:** Use lazy 2-seed `min(s1, s2)` from a rotating seed pool in-loop and **`>= 5` unseen seeds** at freeze (never discard `s2/s3` `ipSAE`). On seed-epoch rotation, re-evaluate `cur_seqs` (`reason="seed_rotate_reeval"`) while tracking global `best_eval` separately. Scale MCMC `T_init -> T_final` to `ΔJ_noise` (`0.25 -> 0.05`, `exp half_life=35`, `t_min=0.05` floor) for `15–25%` acceptance, and stop via **plateau convergence** (`plateau_enabled=True`: `min_steps=60`, `plateau_patience=45` across `>= 2` seed rotations, `plateau_min_delta=0.05` on rotated-seed `best_J`, `max_steps=300`, keeping step-45 dead-seed kill gate; NEVER truncate climbing runs at a fixed step cap, `W11-27`); NEVER polish diffusion noise (`ipTM < 0.45`).
- [ ] **Bounded Losses & Relax-Before-Filter:** Bound steric clash penalties to `O(1)` via log barrier (`w_trig*I(fb>0) + w_cap*min(1, log1p(fb)/log1p(scale))`, ceiling `<= 2.0`). Evaluate negative counter-screens unconditionally (no threshold-skip hacks). Score pre-MPNN diffusion backbone clashes on **mainchain `N/CA/C/O` (+ `CB`) atoms only** (`W11-33`; never reject placeholder sidechains) and check `all-atom` clashes only AFTER `LigandMPNN` (`--ligand_mpnn_use_atom_context 1 --ligand_mpnn_use_side_chain_context 1`) + sidechain packing/`tmol` (`< 2.2 Å` holo clash cutoff, `0` BUNS; reserve `+1e6` veto strictly for real steric crushing `<1.50 Å`, `c185>=2`, `c220>=6`, broken bond `>2.20 Å`, `Rg < 0.6*ref`).
- [ ] **Un-Diluted Pairwise Scoring & In-Loop Rigidity:** Use exact **`chain_pair_iptm[binder][target]`** (never `chain_iptm`) and Dunbrack **`ipSAE_min` (`PAE <= 10 Å`)** for proteins (`ctld_comp_iface_pae <= 8.0 Å`). Enforce `apo` rigidity (`apo_pLDDT >= 85–88`, `apo_ca_rmsd <= 1.5 Å`, `ss_frac >= 0.55`, `n_ss >= 3`, `rg_norm <= 2.55–2.70`). Disable bulk in-loop MPNN (`mpnn_project_interval = 0` or `<= 4` distal `rASA >= 0.35`, `>8 Å` from interface).
- [ ] **Affinity Attenuation Rule:** NEVER rank affinity/attenuation mutations by standalone `AF3 ipTM` (`ρ ≈ -0.02` vs `Kd`); rank with **`StaB-ddG` + `ThermoMPNN-D` + `tmol 0.2.0` concordance** and use AF3 solely as a binary pose-preservation gate (`CA RMSD <= 1.5 Å`).

## 3. Universal Freeze Gates, MSA/Sequence Hygiene, Tooling & Compute
- [ ] **Universal Freeze Gates (`>= 5` unseen seeds):** Pass `apo` non-collapse, **`apo 2x` homodimer domain-swap ban (`homodimer_ipSAE < 0.30` AND `homodimer_ipTM < 0.25`)**, intact full-length holo + bare/off-target counter-screens, calibrated multi-patch `-ctl` (`ipTM < 0.35` across ALL domains), and `100 ns` explicit-solvent `gmx MD`.
- [ ] **Natural Domain MSA Law (`W11-19`) & Sequence Hygiene:** Retain deep unpaired MSAs (`pairedMsa=""`) for natural domains (e.g., `Gal3C`, `CD16a`, bNAbs — never fold at `N_MSA=1`), mask pocket homolog cols to `'-'` (`templates=[]`) for `-ctl` (`7A_ctl`), and use `N_MSA=1` + `pairedMsa=""` for *de novo* sequences. Enforce **`0 Cys / 0 Pro / 0 N-X-S/T sequon`** on all *de novo* constructs (re-scan full sequence after every point mutant; segregate verified native waivers). Default to **tagless / cleavable SUMO-His** expression unless testing N/C polarity across all 3 oracles.
- [ ] **Tool Stack, mmCIF & Worker Gates:**
  - **Approved:** `RFD4-Proteina v0.0.3` (`real_seq`, `~metrics`, ignore buggy `ppi.pass` `#59`), `SolubleMPNN` (protein-only anchors), `LigandMPNN` (`--ligand_mpnn_use_atom_context 1 --ligand_mpnn_use_side_chain_context 1` for glycan/metal, `W11-28`), official `AF3`, `af3_hall`, `tmol 0.2.0` (protein-only; NEVER sugar interfaces, `0` carbohydrate CCDs `W11-37`), `Rosetta 2021.16 -include_sugars -auto_setup_metals` (glycan `ΔE_polar_gly` & `BUNS`), `StaB-ddG`, `ThermoMPNN-D`, `ReGlyco`, `100 ns gmx MD`. **Retired:** `RFD3`, `BoltzGen`, `Boltz-2`, `Protenix` (`W11-30`: failed `7A_ctl` at `gly_iptm = 0.8614`).
  - **`RFD4` mmCIF Parity (`W11-21`):** Enforce exact 29-column `_atom_site` parity and clean chain separation (`HETATM X UNK` on `B`, `0` `ATOM` on `B`).
  - **Colab/HPC, GPU Right-Sizing & Unit-Test Hygiene:** Wrap every Colab run in `--config <tmp>` + `try/finally colab stop -s <sess>` (NO `colab drivemount`; GFE caps `/api/contents/` JSON PUTs at **`32 MB`**, so raw `> 24 MB` dies — chunk files `> 16 MiB` into `<= 16 MiB` parts `~21.3 MiB` Base64 JSON or use `rsync --partial` over `colab ssh --proxy-mode` + remote `cat && rm -f` + `sha256sum` + `finally: rm -rf`, `W11-34`); `continue` across GPU tiers (`A100,L4` default, backoff only after all fail) and launch/poll via native Jupyter **`colab exec`** (`Popen(..., start_new_session=True, close_fds=True)`, `<1s`, zero SSH `429`/FD lock; `W11-25`, `W11-28`, `W11-29`). For Colab `alphafold3 3.0.1` (`--run_data_pipeline=false`), require C++ `pip install --no-deps .` + `build_data` (`chemical_component_sets.pickle`), `XLA_FLAGS="--xla_gpu_enable_triton_gemm=false"`, `JAX_COMPILATION_CACHE_DIR=/tmp/jax_cache_${GPU_TAG}`, and `TF_FORCE_UNIFIED_MEMORY=true / XLA_CLIENT_MEM_FRACTION=3.2` on `L4 24GB`. **GPU Right-Sizing Law (`W11-26`):** compute peak VRAM (`weights + bs × L^2 × pair_dim`) first; NEVER use `--high-mem`/`80 GB` unless `L > 700` tokens; saturate VRAM via `select_rfd4_batch_ladder` (`bs=8` on `A100-40GB`, `bs=4` on `L4 24GB`), and route diffusion/Pairformer to HBM2 `A100-40GB` vs parallel MD/MPNN/AF2/ddG to `L4 24GB` (`30.3` vs `19.5 TFLOPS` FP32 at `< half` CU/hr). Run `nvidia-smi` + `del runner; gc.collect()` before `1536`-token AF3; pass exact-kwarg-signature numerical unit tests (NO `**kwargs` mocks hiding `base_sleep_s` vs `retry_delay_s`, `W11-35`; incl. `Pc @ R.T - Qc`, hoisted `mk_afdesign_model`, `.tar` cleanup) + `argon_audit.py --check-round`; flush `docs/HANDOFF.md` (`<=80` lines) + `logs/audit_*.json` + `git commit` at every transition.

---

## Living Update Mandate & References
Whenever **ANY** new workflow flaw, scoring bug, AF3/diffusion artifact, or biophysical mistake is discovered:
1. Append a dated row to [`references/incident_ledger.md`](references/incident_ledger.md) (`75` rows: `S1-01..W11-37, GOV-01`) and update [`references/anti_patterns.md`](references/anti_patterns.md) (`8` Root-Cause Buckets).
2. Add the guardrail to this root `SKILL.md` or the relevant child `SKILL.md`, audit with `Argon`, and run `gemini-sync` (`0` secrets/PII/internal IPs).
