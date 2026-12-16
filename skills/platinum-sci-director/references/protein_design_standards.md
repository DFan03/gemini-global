

---

## 0. Evergreen Architectural Principles vs Dynamic SOTA Tool Selection (User Decision 2026-11-24)
1. **Never Freeze Static Skill Tool Defaults:** External agent skills (for example, Chaperone's hardcoded `RFD3` / `AF2` tool defaults) age rapidly as stronger generators, inverse folders, refold oracles, and domain scorers appear. Keep **Evergreen Architectural Principles** (Sections 1–3 below: composable dataframe blocks + lineage, parameter/fold-back validation guards, intact-proenzyme triage + `-ctl` negative controls) strictly separated from **Tool/Model Selection**.
2. **Mandatory Phase 0 Live SOTA Sweep:** Every new target wave, redesign, or scoring plan MUST begin with live `Silicon` (recent GitHub repos/commits/releases) + `Carbon` (recent `bioRxiv`/`arXiv`/`PubMed` preprints via `deepseek-flash`) scouting across **both major labs (Baker Lab/IPD/RosettaCommons, NVIDIA Digital Bio/BioNeMo, Anthropic, DeepMind) AND smaller/niche academic organizations** (glycobiology, interface metrics, physics, solubility — e.g., `ReGlyco`, `GlycoShape`, `ipSAE`), summarized in a `SOTA Tool-Selection Table` for human check (+ Rule 6 `tool_dossier` before running any newly selected tool).

---

## 1. Baker Lab Chaperone Standard (Evergreen: Composable Dataframe Blocks & Lineage)
1. **Typed Stage Contracts:** Structure every pipeline as discrete, restartable blocks (`B1_backbone -> B2_geom_filter -> B3_inverse_fold -> B4_single_domain_refold -> B5_multidomain_competition -> B6_controls_and_pse`) where each block reads an upstream TSV/JSONL dataframe and writes a new stage dataframe + `.done_<stage>` sentinel.
2. **Immutable Lineage Keys:** Every row must carry `parent_backbone_id`, `track_label` (`SolubleMPNN` vs `RFD4-raw`), `design_id`, and `target_span`. Never overwrite or drop failed rows silently — keep stage funnel counts auditable from raw backbones to final picks.
3. **Scaffold-Level Independence:** Multiple sequences inverse-folded onto the same backbone (`BB25-A..E`) share one `parent_backbone_id`. Always report both **sequence count** and **distinct scaffold count**; nominate diverse scaffolds for wet-lab synthesis.

---

## 2. NVIDIA BioNeMo (`bionemo-agent-toolkit`) Validation Guards
*(Distilled from `docs/skill_comparison_bionemo.md`; NIM cloud/Docker endpoints are forbidden on company data, but parameter & validation guards apply to local installs.)*
1. **Generative Backbones Are Unvalidated Hypotheses:** RFD4-Proteina (`task: generation` with annotated mmCIF / `condition_spec`; legacy RFdiffusion `contigs`/`hotspot_res` flags do NOT apply) has no built-in refolding oracle in our environment. Every candidate requires an orthogonal structure-prediction fold-back check (`AF3`, `Boltz-2`, or `Chai-1`).
2. **Explicit Predictor Bounds & Audit Logging:**
   - Log exact `recycling_steps` (e.g., `3`), `sampling_steps` (e.g., `200`), `diffusion_samples`, and `step_scale` (Boltz-2 default `1.638`) in the run manifest.
   - Verify output completeness: **`n_predicted_structures == diffusion_samples`**; flag low-confidence predictions rather than dropping them unlogged, and treat predicted affinity/dG strictly as a secondary ranking signal, never a sole gate.
3. **Inverse-Folding Hygiene:**
   - Exclude the wild-type/input native row when counting or scoring MPNN outputs.
   - Verify residue exclusions (`0 Cys / 0 Pro`) directly on output sequences (`cys_cnt == 0`, `pro_cnt == 0`) — never trust CLI flags without sequence assertion.
   - Require monomer fold-back (`monomer_rmsd <= 2.0 Å`) alongside complex refolding so binders are not intrinsically disordered traps.

---

## 3. Anthropic Claude Science Triage & Experimental Controls
2. **Matched `-ctl` Negative Controls:** Pair every wet-lab design 1:1 with an interface-scrambled negative control (`-ctl`) on the same scaffold that folds cleanly as a monomer (`RMSD <= 2.0 Å`), obeys `0 Cys / 0 Pro`, and fails target-site complex formation in AF3.
3. **Multi-Gate Pre-Wet-Lab Ranking:** Combine orthogonal gates (`ipTM`, `ipSAE`, complex `RMSD`, post-relax `SASA` burial, multi-domain competition `ipTM`/burial, `ReGlyco` glycan steric clash differential, and Rosetta/amber `E_site` interface energy) rather than sorting on a single confidence metric.

---


|---|---|---|
| **Binder length window (`v2`)** | Compact **`60–100 aa`** binders doubled raw intact yield vs `70–120 aa` (`26.0%` vs `12.0%`) with fewer distal domain collisions. | Default primary binder length sweep to **`60–100 aa`** unless target geometry dictates otherwise. |
| **Standard ProteinMPNN vs SolubleMPNN (`v2_soluble`, `v4_big`)** | Controlled A/B on identical `45` `v2` backbones: **SolubleMPNN** (`0 C/P`, `Ala <= 25%`, `0 N-X-S/T`) gave `+20%` clean sequences, **`2.5×` buried passers**, and **`4×` CTLD-resistant winners** (`4` vs `1`); in `v4_big` (`900` seqs) yielded `27` intact-buried passers (`27/27` monomer OK, `27/27` ReGlyco `6/6` blocked) and `9` winners. | Use **SolubleMPNN** (`--bias_AA "C:-100,P:-100"`, `Ala <= 25%`, `0` binder `N-X-S/T` sequons) as the primary sequence design engine. |
| **Pre-MPNN RFD4 sequences (`v3` vs `v4_rfd4raw`)** | Small-N point repair (`v3`, `45` BBs) gave `0/71` hits, whereas screening all `193` unmodified **`0-Cys` pre-MPNN RFD4** structures in `v4_rfd4raw` yielded `4` buried passers and **`1` top-tier CTLD-resistant winner (`RFD4-25A`: `S4 ipTM=0.85, arm2 ipTM=0.81, 100% burial, 0 clashes`)**, while SolubleMPNN still gave `9×` more winners (`9` vs `1`). | Run a **dual-track inverse-folding stage**: primary **SolubleMPNN (`0 C/P`)** track + auxiliary **unmodified `0-Cys` pre-MPNN RFD4** track, keeping pre-MPNN designs strictly segregated under **`RFD4-*`** IDs with explicit Pro/sequon flags. |
| **Unburied `gate2` decoys** | High-`ipTM` complexes can bind adjacent faces while leaving the target Asn solvent-exposed (useless for glycosylation occupancy readout). | Enforce **strict pre-relax AND post-relax target-Asn `SASA >= 75%`** (`buried_frac >= 0.75`) plus `ReGlyco` steric-block verification; generate `.pse` files strictly for final winners. |
