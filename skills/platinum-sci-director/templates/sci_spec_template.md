# Scientific Specification: `<CAMPAIGN_OR_CHANGE_ID>`

**Decision / Recommendation (1 line):** **<Default methodological choice + target/cohort scope; state whether ready for dry-run sign-off>.**

- **Author:** `Pt · Platinum` (`~/.gemini/skills/platinum-sci-director/`)
- **Date (UTC):** `YYYY-MM-DD`
- **Linked `TASK.md` Questions:** `<e.g., Q1.1, Q2.2>`
- **Input Dossiers & Lit Notes:** `docs/tool_dossiers/<tool>.md`, `reference/literature/papers/<citekey>.md`

---

## 0. `phase_0_sota_tools` — Mandatory Live SOTA Tool-Picking Gate (`Silicon` + `Carbon`)
> **Anti-Staleness Rule (User Decision 2026-11-24):** Separate **Evergreen Architectural Principles** (Chaperone dataframe-block lineage, BioNeMo fold-back validation guards, Claude Science intact-context & `-ctl` controls) from **Tool/Model Selection**. NEVER copy-paste frozen legacy defaults (e.g., `RFD3`, `AF2`) from static skills. Run fresh `Silicon` (recent GitHub repos/commits/releases) + `Carbon` (recent `bioRxiv`/`arXiv`/`PubMed` preprints via firewalled `deepseek-flash`) sweeps across **both Tier-1 orgs (Baker Lab/IPD/RosettaCommons, NVIDIA Digital Bio/BioNeMo, Anthropic, DeepMind) AND smaller/niche academic labs** (glycobiology, scoring, physics, solubility: e.g., `ReGlyco`, `GlycoShape`, `ipSAE`) before locking this plan.

- **Sweep Timestamp (UTC) & Query Scope:** `<YYYY-MM-DD; Silicon GitHub queries + Carbon preprint queries>`

| Pipeline Stage | Installed Baseline (`work`) | New SOTA Candidate (Tier-1 Orgs) | Niche / Specialist Lab Tool | Selected Tool & Rationale | Rule 6 Dossier (`docs/tool_dossiers/`) |
|---|---|---|---|---|---|
| **Backbone Generation** | `<e.g., RFD4-Proteina>` | `<Recent Baker/IPD, NVIDIA, DeepMind release>` | `<Specialist motif/ensemble generator>` | `<Pick + why>` | `<Existing or NEW required>` |
| **Inverse Folding / Solubility** | `<e.g., SolubleMPNN>` | `<Recent LigandMPNN/Foundry/BioNeMo update>` | `<Niche solubility/electrostatics model>` | `<Pick + why>` | `<Existing or NEW required>` |
| **Refold & Competition Oracle** | `<e.g., AF3 / Boltz-2 / Chai-1>` | `<Recent structure/affinity predictor>` | `<Conformational ensemble / state scorer>` | `<Pick + why>` | `<Existing or NEW required>` |
| **Interface, Physics & Glycan Triage** | `<e.g., ipSAE + Rosetta/tmol + ReGlyco>` | `<Recent Tier-1 scoring update>` | `<Niche glycobiology/scoring gem, e.g., GlycoShape>` | `<Pick + why>` | `<Existing or NEW required>` |

- **New Tool Dossier Gate (`CLAUDE.md` Rule 6):** `<None needed (all selected tools have current dossiers) | BLOCKED until Silicon compiles docs/tool_dossiers/<new_tool>.md and Human approves>`

---

## 1. `hypothesis` — Falsifiable Prediction & Unit of Independence
- **Biological / Biophysical Question:** `<Exact site, conformational state, and steric/glycosylation readout objective>`
- **Falsifiable Prediction:** `<e.g., Intact multi-domain RFD4 generation (60-100 aa) + SolubleMPNN will achieve >= X% post-relax buried_frac >= 0.75 and >= Y independent CTLD-clean backbones>`
- **Unit of Independence (`methods-referee`):** `parent_backbone_id` (sequences sharing a backbone are nested technical samples, never independent replicates).
- **Variants / Cohorts Pre-Declared (all must be reported, including 0-hit tracks):**
  1. Primary track: `<e.g., SolubleMPNN (0 Cys, 0 Pro, Ala <= 25%, 0 N-X-S/T)>`
  2. Comparator / auxiliary track: `<e.g., Separately labeled RFD4-* 0-Cys pre-MPNN raw structures>`

---

## 2. Method Options Comparison
| Option | Science Pro / Con | Compute & Efficiency Pro / Con | Recommendation |
|---|---|---|---|
| **Option A (Recommended Default)** | `<Biophysical rigor, domain clash guard, bias control>` | `<GPU hours, wall-clock, shard parallelism>` | **DEFAULT** |
| **Option B** | `<Alternative trade-off>` | `<Cost / throughput trade-off>` | Fallback |

---

## 3. `block_io_schema` — Baker Lab Chaperone Dataframe Block Contracts
Every stage consumes and emits a versioned TSV/JSONL table preserving immutable lineage keys (`campaign_id`, `target_site`, `parent_backbone_id`, `track_label`, `design_id`).

| Block # | Stage Name | Tool & Pinned Dossier | Input Schema (Key Columns) | Key Parameters & BioNeMo Bounds | Output Schema (Added Columns) | Checkpoint Marker |
|---|---|---|---|---|---|---|
| **B1** | **Backbone Generation** | `RFD4-Proteina` (`rfd4_proteina.md`) | `target_pdb`, `domain_span`, `hotspot_spec`, `length_range` | `task=generation` (unvalidated candidates); interior hotspots away from domain necks | `parent_backbone_id`, `bb_pdb_path`, `binder_len`, `rfd4_raw_seq` | `.done_b1_rfd4` |
| **B2** | **Intact Pre-Filter** | Geometry / Clash Script | `B1` dataframe + whole-proenzyme structure | Pre-screen target proximity + intact neighbor/neck heavy-atom clash check | `pre_sasa_buried`, `intact_bb_clash_cnt`, `b2_pass` | `.done_b2_filter` |
| **B3** | **Inverse Folding (Dual Track)** | `SolubleMPNN` + `0-Cys` RFD4 raw | `B2` survivors (`b2_pass == True`) | Track A (`MPNN`): `--bias_AA "C:-100,P:-100"`, exclude WT native row, `Ala <= 25%`, `0 N-X-S/T`; Track B (`RFD4-*`): unmodified `0-Cys` pre-MPNN labeled `RFD4-*` | `design_id`, `track_label`, `binder_seq`, `cys_cnt`, `pro_cnt`, `sequon_cnt`, `mpnn_score` | `.done_b3_seq` |
| **B4** | **Single-Domain Refold & Relax Oracle** | `AF3` / `Boltz-2` + Relax | `B3` sequences + clean local domain | BioNeMo check: `n_structures == diffusion_samples`; record `recycling`, `sampling_steps`, `step_scale`; monomer self-fold check | `s_dom_iptm`, `s_dom_ipsae`, `complex_rmsd`, `monomer_rmsd`, `post_relax_sasa_buried`, `interface_dG` | `.done_b4_refold` |
| **B5** | **Multi-Domain Competition & Whole-Enzyme Gate** | `AF3` multi-domain + Whole-Enzyme Graft + `ReGlyco` | `B4` buried passers (`post_relax_sasa_buried >= 0.75`) | Refold against multi-domain span (`arm` / neighbors) to expose hydrophobic interdomain decoys; `ReGlyco` fixed-protein `--offline` ensemble differential | `multidom_iptm`, `multidom_sasa_buried`, `whole_enz_clash_3A`, `reglyco_blocked_frac`, `winner_flag` | `.done_b5_compete` |
| **B6** | **Control Pairing & Packaging** | `-ctl` Scrambler + PyMOL Winner Render | Final winners ONLY (`winner_flag == True`) | 1:1 interface-scrambled `-ctl` per winner; `.pse` sessions strictly on final winners + controls | `ctl_id`, `ctl_seq`, `ctl_monomer_rmsd`, `ctl_target_iptm`, `pse_path` | `.done_b6_controls` |

---

## 4. `hard_gates` — Quantitative Acceptance & Rejection Criteria
- [ ] **Composition Gate:** `cys_cnt == 0` AND `pro_cnt == 0` for all `MPNN`/`SolubleMPNN` designs (hard-fail otherwise). Any pre-MPNN `0-Cys` RFD4 candidate carries `track_label = RFD4-*` (`cys_cnt == 0`, Pro/sequon counts explicitly tabulated).
- [ ] **Monomer Foldability Gate:** Binder-alone fold-back `monomer_rmsd <= <2.0> Å` and `monomer_plddt >= <80>`.
- [ ] **Complex Self-Consistency Gate:** Clean single-domain refold `complex_rmsd <= <2.5-3.5> Å`, `s_dom_iptm >= <cutoff>`, `s_dom_ipsae >= <cutoff>`.
- [ ] **Strict Epitope Burial Gate:** Both pre-relax and **post-relax target Asn `SASA` burial `>= 75%`** (`buried_frac >= 0.75`). Zero unburied `gate2` decoys promoted.
- [ ] **Multi-Domain Competition & Intact Proenzyme Gate:** Retains on-site burial (`multidom_sasa_buried >= 0.75`) in multi-domain AF3 competition AND passes whole-proenzyme steric grafting (`whole_enz_clash_3A == 0` preferred, hard bound specified).
- [ ] **Render Hygiene:** `.pse` 3D sessions generated **ONLY** for final multi-gate winners and their matched `-ctl` controls.

---

## 5. `negative_controls` — Matched `-ctl` Experimental Pairing
- **Design Rule:** Every nominated wet-lab candidate `X` must pair 1:1 with `X-ctl` derived from the **same parent scaffold**.
- **Perturbation Mechanism:** Scramble/mutate interface contact residues (`<= 4.5 Å` to target) while preserving non-interface core packing, total length, `0 Cys / 0 Pro` rule, net charge/solubility profile, and monomer fold (`ctl_monomer_rmsd <= 2.0 Å`).
- **Negative Verification:** Confirm ablated target binding in clean-domain AF3 refold (`ctl_target_iptm <= 0.35` or `ctl_sasa_buried == 0%`).

---

## 6. `dry_run_plan` — Pre-Batch Smoke & Human Approval Gate
- **Scope:** `1` target state, `<4-8>` RFD4 backbones -> `<16-32>` SolubleMPNN sequences -> full `B1..B6` pipeline end-to-end under `/data/dongli/pd/runs/<date>_<name>_dryrun/`.
- **Estimated Compute & Resource Cap:** `<e.g., ~12 min on 1x A100 + 32 CPU threads; verify nvidia-smi idle first>`.
- **Dry-Run Pass Checks:**
  1. All `.done_b1`..`.done_b6` checkpoints and lineage columns populated with zero NaN/schema drift.
  2. `0 Cys / 0 Pro` enforced (`MPNN`) and `RFD4-*` separation verified.
  3. Parameter log confirms exact `recycling`, `sampling_steps`, `step_scale`, and `n_structures == diffusion_samples`.
- **Mandatory Pause:** Report `"dry run passed"` + summary table to `Main` -> **STOP and await explicit User sign-off** before launching the full production run.

---

## 7. `methods-referee` Self-Audit & Open Questions for Human Check
- **Blocking Issues:** `<None | List>`
- **Human Decisions Needed:**
  1. `<Approve target domain span & hotspot residues?>`
  2. `<Approve dry-run launch on work?>`
