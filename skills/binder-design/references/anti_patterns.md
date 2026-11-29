# Binder Design Anti-Pattern Lookup (8 Root-Cause Buckets, `62` Incidents)

Organized failure-mode lookup covering all **`62`** chronological incidents in [`incident_ledger.md`](incident_ledger.md). Check the relevant bucket BEFORE designing, cropping, scoring, fusing, or launching compute.

---

## Bucket 1 — Target Cropping, Cut Scars & Hinges
*Incidents: `S1-03`, `S1-06`, `S2-06`, `S2-09`, `W10-06`, `W10-07`, `W10-09`, `W10-10`, `W10-11`, `W10-14`, `W10-15`, `W11-01`, `W11-06`*
- **Never** use a raw cut domain exposing `>= 3` buried hydrophobic residues or `ΔHyd_SASA > 250 Å²` (`W11-01`, `411..726` `<411` cut exposed `21` buried CTLD res/`7` hyd) **-> Always** audit `< 5 Å` cut contacts + `ΔHyd_SASA` and apply an approved mitigation (clean linker crop + `FullBareStericMap`, natural capping domain, or intact `full994`).
- **Never** infer fold-class bans (e.g., `REQUIRE_ALL_BETA=1`, Wave 3 `0/70`) from cropped-target drift **`-> Always`** run dead `-ctl` (`r5_ctl`, `GB1`) + MSA audit + intact target + `tmol 0.2.0` forensics first (`W10-10`, `W10-11`, `W11-01`).
- **Never** cut across an inter-domain disulfide (`C727–C860`), omit disordered loops from exclusion (`630..669`), omit flanking steric walls inside `R_void <= 28 Å`, or AF3-template a hinged interface (`LCCL<->Sushi4` `15.30 Å`) **`-> Always`** verify `0` unpaired Cys (`SG–SG < 3.0 Å`), run a `30–60 s` Step-0 apo AF3 rigidity gate, and exclude verified disordered loops from rigid-apo clash (`W10-09`, `W10-14`).
- **Never** use backbone-only `inert_ser` steric walls in RFD4 (`0/12` vs `8/12` `real_seq`, `p=0.00135`) or target polar-only convex patches (`0.5%` hyd `Cavity 1`, `1,068 Å²` ceiling) **`-> Always`** use `real_seq`, audit Shrake-Rupley SASA (`>= 1,100 Å²` capacity), and screen candidate seeds against `FullBareStericMap` + `2-min` Step-0 AF3 (`W10-06`, `W10-07`, `W11-06`).
- **Never** rely on `411..726` truncated `CTLD` hinge artifacts (`13–18.6 Å`) or include decoy flanking tails (`arm1` `209/223` off-site) **`-> Always`** validate fusion/domain engagement directly on intact full-length protein (`S1-03`, `S1-06`, `W10-15`).

## Bucket 2 — Oracle Overfitting, Artifacts & Reward Hacks
*Incidents: `S1-02`, `S2-03`, `S2-06`, `S2-08`, `S2-10`, `W10-04`, `W10-07`, `W10-12`, `W11-03`, `W11-04`, `W11-12`, `W11-13`*
- **Never** accept single-seed hallucination/MCMC (`B2_ntf2_04_full` `0.58->0.08`; `w7_h1_7a` lucky-`N523` `step=0`) **`-> Always`** use lazy 2-seed `min(s1, s2)` in-loop and `>= 5` unseen seeds at freeze (`S2-10`, `W10-04`).
- **Never** rotate MCMC evaluation seeds without re-evaluating `cur_seqs` on the new `(s1, s2)` epoch (`0/47` ratchet freeze) or run cold `T = 0.017–0.025` on `ΔJ ~ 0.15–0.35` (`4.1%` freeze) **`-> Always`** log `reason="seed_rotate_reeval"` on epoch change (`W11-12`) and scale `T_init=0.25 -> T_final=0.05` (`half_life=35`) (`W11-13`).
- **Never** use uncapped linear steric penalties (`-0.15*fb` detachment hack) or unnormalized raw clash counts (`ctld_clash` `100–1000x` swamp) **`-> Always`** bound clash penalties to `O(1)` via log barrier (`ceiling <= 2.0`, `W10-07`, `W11-03`).
- **Never** apply `+1e6` nuclear veto to `clash22 == 1` pre-relax raw AF3 contacts (`9/9` vetoed `step 16` `0.527`) or skip counter-screens below a threshold (`0.78` selectivity-skip hack) **`-> Always`** reserve `+1e6` for real crushing (`<1.50 Å`, `c185>=2`, `c220>=6`, broken bond `>2.20 Å`, `Rg < 0.6*ref`), relax before hard filtering, and score counter-states unconditionally (`S1-02`, `W10-12`, `W11-04`).
- **Never** polish diffusion noise (`ipTM < 0.45`), rely on `Boltz-2` (`0.64–0.95` FPs), or optimize single-state `+target` without `-bare`/`-offsite`/monomer fold gates (`apo_pLDDT >= 85`, `RMSD <= 1.5 Å`, `rg_norm <= 2.70`, `n_ss >= 3`) (`S2-03`, `S2-06`, `S2-08`, `W10-07`).

## Bucket 3 — Scoring, Geometry & Math Bugs
*Incidents: `S1-05`, `S2-05`, `W10-01`, `W10-03`, `W10-11`, `W10-14`, `W10-16`, `W10-17`, `W11-08`, `W11-09`, `W11-16`*
- **Never** read chain-averaged `chain_iptm[1]` (`1/13` glycan dilution), score ligands with `d0_protein(n<=27)=1.039 Å` (`ipsae_glycan ~ 0.014`), or take `max` over sugar chains **`-> Always`** use `chain_pair_iptm[binder][target]`, `d0_glycan = 4.0 Å` for ligand PAE blocks, Dunbrack `ipSAE_min` (`PAE <= 10 Å`) for proteins, and sub-epitope mean (`S2-05`, `W10-01`, `W11-08`).
- **Never** apply target-aligned `rmsd_core` to flexible-hinge glycan binders (`24.7–63.0 Å` noise, `2.5%` acceptance) **`-> Always`** set `w5_rmsd_core = 0.0` and enforce binder-aligned `apo_vs_holo_ca_rmsd <= 1.5 Å` (`W11-09`).
- **Never** use `3.0 Å` clash cutoffs on native holo AF3 (`2.55 Å` H-bonds), omit mature-chain offsets (`-25 aa`), silently drop unknown `glycan_mode` strings (`n523_only` `else:` zeroing), or discard `s2/s3` `ipSAE` **`-> Always`** use `2.2 Å` holo clash, explicit residue/chain maps, and multi-seed mean `ipSAE` (`W10-03`, `W10-11`, `W10-14`, `W10-17`).
- **Never** rank attenuation mutations by standalone `AF3 ipTM` (`ρ ≈ -0.02` vs `Kd`) or omit `.T` in row-vector Kabsch alignment (`Pc @ R` gave `29.16 Å` vs `0.00 Å`) **`-> Always`** use `StaB-ddG + ThermoMPNN-D + tmol` concordance + binary pose `RMSD <= 1.5 Å`, and unit-test `Pc @ R.T - Qc` (`S1-05`, `W10-16`, `W11-16`).

## Bucket 4 — MSA Leakage & Control Calibration
*Incidents: `W10-02`, `W10-05`, `W10-10`, `W10-12`, `W11-19`, `W11-22`*
- **Never** attach `pairedMsa` (`13,487` rows pulled Factor C `0.03–0.04`) to *de novo* or chimeric constructs **`-> Always`** clear `pairedMsa=""` (`W10-12`).
- **Never** fold natural domains (`Gal3C`, `CD16a`, bNAbs) at `N_MSA=1` (`apo_pLDDT 95 -> 51.54`) or splice internal insertions without splitting the host MSA **`-> Always`** retain unpaired MSAs for natural domains (`N_MSA >> 1`), use `N_MSA=1` for *de novo*, and insert `'-' * len(L1+Guest+L2)` inside split host homolog rows (`W10-02`, `W11-19`, `W11-22`).
- **Never** test AF3 `-ctl` using a single point mutation inside an unmasked MSA (`Gal3C-R186S` scored `0.89`) or a small-patch knockout (`r5_ctl` drifted `0.46–0.49` onto `CTLD`/`Sushi4`) **`-> Always`** use `7A_ctl` (`7` pocket cols masked `'-'`, `templates=[]`) for natural lectins and multi-patch pocket+backside ablation verified `< 0.35` across ALL domains (`W10-05`, `W10-10`, `W10-12`).

## Bucket 5 — Sequence Design, MPNN & Hygiene
*Incidents: `S1-07`, `S1-08`, `S2-04`, `W10-10`, `W10-11`, `W11-10`, `W11-17`, `W11-20`, `W11-23`*
- **Never** skip full MPNN redesign (`v3_native` `0/71`), strip pocket sidechains without `--ligand_mpnn_use_atom_context 1`, or run protein-only `SolubleMPNN` on glycan/metal-coordinating pockets **`-> Always`** use `SolubleMPNN` for protein anchors and `LigandMPNN --ligand_mpnn_use_atom_context 1` for glycan/`Ca2+` pockets (`S1-07`, `S2-04`, `W11-20`).
- **Never** run unrestricted per-step in-loop MPNN (`43–59 aa` shock jumps -> `0/8`) or starve interface Trp via default BLOSUM62 (`0` Trp in `T3_step10`) **`-> Always`** set `mpnn_project_interval = 0` (or `<= 4` distal `rASA >= 0.35`, `> 8 Å`), polish surface post-MCMC, and set `W:+2.8, Y:+2.0, blosum_temp=1.5, w_max_count=4, wf_cap_frac=0.08` (`W11-10`, `W11-17`).
- **Never** assert raw RFD4 placeholder hydrophobicity pre-MPNN (`ac1dac9`), omit `N:-2.5` sequon rescue (`11/24` dropout), or miss point-mutant sequons (`R27N` -> `NFT`) **`-> Always`** enforce `0 Cys / 0 Pro / 0 N-X-S/T` post-MPNN and post-mutant (`S1-08`, `W10-10`, `W10-11`, plus `apo -Ca2+ pLDDT >= 88` for metal sites `W11-23`).

## Bucket 6 — Glycan Chemistry, Stereo & Competition
*Incidents: `S2-01`, `S2-02`, `S2-04`, `S2-09`, `S2-10`, `S2-11`, `W10-03`, `W10-06`, `W11-05`, `W11-08`, `W11-11`, `W11-14`, `W11-15`, `W11-17`, `W11-18`, `W11-23`, `W11-24`*
- **Never** design detached free-sugar pockets (`180–1,113` enzyme clashes), use SMILES instead of CCD + `bondedAtomPairs`, or freeze mobile `A3G3F` tips (`N(GAL)`) **`-> Always`** design in-context (`1–3` sugar tip-capping socket or composite groove), target `top2_contacted_f_bur_gly`, score `CH–π` across ALL 12 sugars (`D..N`, fixing `H/K/N`-only `W11-14`), satisfy `0` BUNS, and enforce `s4 >= 0.80–0.85` + `CH–π` or `M2` avidity (`S2-02`, `S2-11`, `W10-03`, `W11-08`, `W11-18`).
- **Never** expect Cartesian `tmol` FastRelax to invert pre-existing AF3 C1 chiral flips (`0/5` `F/L/N` flips), apply a blanket `2.5 Å` clash cutoff to a `Ca2+`-coordinated sugar (`Asp.OD2–GAL.O4 = 2.476 Å`), or reject raw AF3 on `1.18–1.22 Å` `ND2–C1` / peripheral anomers **`-> Always`** use `<= 2.2 Å` on the coordinated sugar (`2.5 Å` on non-coordinated off-target sugars, `W11-24`) plus `nd2_c1_lo = 1.10 Å` and `root R1 + contacted <4.5 Å` C1 checks in `raw_af3_mode=True` (`S2-01`, `S2-10`, `W11-05`, `W11-11`, `W11-15`).
- **Never** validate `N624` binders against isolated `N523` only (`Wave 9` `0/15` dual collapse) or pass `ReGlyco` without `glycan_contacts_45 >= 8` **`-> Always`** test simultaneous `full994_dual` + `bare` + `n523_only` (`S2-04`, `S2-11`) and scaffold `1AFB` `QPD` / `1KZA` `EPN` for single `Ca2+` (`W11-23`).

## Bucket 7 — Fusion, Anchor-Dominance & Tags
*Incidents: `S1-09`, `S2-11`, `W10-15`, `W10-16`, `W10-17`, `W11-02`, `W11-22`*
- **Never** build `M2`-first linear `15+ aa` spans (`56 Å` gap, `N523` swing) or flexible `GS`-linkers when Single-Domain Rigid Composite or Short/Rigid Dual-Tethered Domain Insertion (`L1/L2 = 2–4 aa`) is viable **`-> Always`** design `M1 -> M2` (`4–6 Å` cushion) and never break loops on BOTH domains (`W10-15`, `W11-02`).
- **Never** leave `M2` un-attenuated (`052_R0` `bare=0.38`, stronger than `-9 kcal/mol`) or skip `apo 2x homodimer` domain-swap gating **`-> Always`** detune `M2` into `-5 to -8 kcal/mol` (`Kd_2 ~ 0.5–5 µM`), include `2–3` un-detuned `R0` wet-lab controls, and gate `homodimer_ipSAE < 0.30 & ipTM < 0.25` (`W10-16`, `W11-02`).
- **Never** run blind un-cleaved `His6` brushing (`tag_c=39–52`) when downstream cleavable SUMO-His is planned **`-> Always`** ship tagless/SUMO-His (or test N/C polarity across all 3 oracles if directly tagged, `S1-09`, `W10-17`).

## Bucket 8 — Pipeline, Tooling, Colab/HPC & Governance
*Incidents: `S1-01`, `S1-04`, `S1-07`, `S2-04`, `S2-07`, `S2-08`, `W10-01`, `W10-08`, `W10-13`, `W11-07`, `W11-16`, `W11-21`, `GOV-01`*
- **Never** use `RFD3`, `BoltzGen`, `Boltz-2`, or `RFD4 ppi.pass` (`#59`); never skip `29-col` mmCIF parity checks or hoist `mk_afdesign_model` inside a `for` loop (`224x` JIT recompile + unlinked `.tar` bloat) **`-> Always`** use `RFD4-Proteina` (`~metrics`, `HETATM UNK` on `B`) / `AF3` / `af3_hall` / `tmol` / `ReGlyco` / `gmx MD` + unit-tested workers (`S2-04`, `S2-07`, `S2-08`, `W10-01`, `W11-16`, `W11-21`).
- **Never** rely on interactive `colab drivemount` for unattended runs, forget `try/finally colab stop -s <sess>`, or pipe-and-launch scripts in one SSH call **`-> Always`** enforce repo-committed scripts, `try/finally stop`, and non-interactive weights (`S1-01`, `W11-07`).
- **Never** leave `argon_audit.py` whitelists/zero-pass guards stale (`n_cand==0`, `FUSION_DUAL_EVOLVED`, 2-domain `rg_norm`, `double_null` box contacts), spawn `Model="inherit"` outside Plan Mode, violate Thin Orchestrator, or leave state only in chat **`-> Always`** gate every round with `argon_audit.py --check-round`, update `docs/HANDOFF.md` (`<=80` lines) + `logs/audit_*.json` + `git commit` at every transition (`S1-04`, `W10-08`, `W10-13`, `GOV-01`).
