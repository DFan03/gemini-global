# Binder Design Incident Ledger (Chronological Post-Mortem Archive)

> Target-agnostic lessons only. Project-specific incidents live in `<project_root>/.agents/skills/<project>-design-lessons/` (e.g. factorC-binder → `factorc-design-lessons`).


---

## Era 1 — Stage 1 Unglycosylated Site Design (`2026-11-19` to `2026-11-24`)

| ID | Date (UTC) | Wave / Context | Failure Mode / Bug | Quantitative Evidence & Symptom | Root Cause | Permanent Fix / Playbook Gate |
|---|---|---|---|---|---|---|
| `S1-01` | `2026-11-19` | Server SSH Launch (`CLAUDE.md`) | Empty remote script executed silently | Piped `cat > file` and launched script in one SSH call; left empty 0-byte file that "ran" silently | Non-atomic remote write + launch in single shell invocation | Write scripts into repo, sync first, then launch detached via `setsid nohup` & verify PID/log (`AGENTS.md`, Bucket 8). |
| `S1-02` | `2026-11-20` | `chai_hall` / Stage 1 Filter (`b1363de`) | Pre-relax filtering discarded salvageable poses or passed unrelaxed geometry | Unrelaxed structures failed or mis-ranked prior to relaxation | Filtering executed before `tmol` / `FastRelax` refinement | Relax immediately after structure prediction before any hard filter (`b1363de`, Bucket 2). |
| `S1-07` | `2026-11-23` | Stage 1 `v3_native` (`71` seqs) & `v2_soluble` (`gate2` bypass) | Native/point-repaired RFD4 `0/71` hits; `gate2` unburied bypass leaked clashing decoy | `v3` gave `0/71` intact on-site complexes (`0.89 A` monomers only); `gate2` bypass let unburied clashing `_sol11` enter relaxation | Skipping full MPNN redesign left poor binding; `gate2` bypassed `buried >= 0.60` pre-relax | Use `SolubleMPNN` (`2.5–4x` buried/CTLD-resistant yield vs vanilla MPNN) and remove `gate2` bypass (Bucket 5, Bucket 8). |
| `S1-08` | `2026-11-24` | Stage 1 `v4_big` (`ac1dac9`) | False rejection of valid RFD4 backbones on raw-seq hydrophobicity | Backbone filter asserted raw RFD4 sequence hydrophobicity before MPNN redesign | Pre-MPNN RFD4 co-designed placeholders can have `0` hydrophobic residues despite valid 3D backbone | Use sequence-agnostic `Rg`/SSE geometry proxies + per-PDB fault isolation pre-MPNN (`ac1dac9`, Bucket 5). |

---

## Era 2 — Stage 2 Mini-Cycle 1 & Overnight Self-Improve (`2026-11-24`)

| ID | Date (UTC) | Wave / Context | Failure Mode / Bug | Quantitative Evidence & Symptom | Root Cause | Permanent Fix / Playbook Gate |
|---|---|---|---|---|---|---|
| `S2-01` | `2026-11-24` | `MC1` (`Arm A`, `59` designs) | `0/59` `glyco_stereo_ok == 0` false-zero on raw AF3 `REC=3` CIFs | `6/6` raw AF3 CIFs (incl. target baselines) failed `[110,130]°` & `[1.35,1.55] A` (`150.7–170.0°`, `min_bond = 1.22–1.34 A`) | Unrelaxed AF3 `REC=3` distorts covalent `ASN:CG-ND2-C1` glycosidic geometry | Restrain-relax prior to stereochemical scoring + distinguish pre-relax `NAG C1-ND2 > 2.80 A` from true hacks (`DRYTEST_REDTEAM_REVIEW.md`, Bucket 6). |
| `S2-03` | `2026-11-24` | `MC1` (`Boltz-2` cross-oracle, `n=12`) | `Boltz-2` false-positive crisis (`0.64–0.95` on `0`-contact non-binders) | `bb07_s1_1` scored `Boltz-2 = 0.9284` despite AF3 `0.20`, `glycan_contacts_45 = 0`, `ΔRASA = 0.00 A^2`, `ReGlyco` `6.76 A` | Read global `dat["iptm"]` (inflated by covalent sugar bonds), omitted `msa_path` (`msa: empty`), and ran zero bare counter-screen | Retire `Boltz-2` from glycan scoring stack; use `AF3` + `tmol 0.2.0` + `ReGlyco` + `gmx MD` (`HANDOFF.md` 2026-11-24, Bucket 2). |
| `S2-04` | `2026-11-24` | `MC1` (`Arm C BoltzGen` & `Track S2`) | `BoltzGen` YAML crash (`20s`), `Track S2` pocket side-chain strip, & `ReGlyco` inverted gate | `Arm C` exited in `20s` twice; `Track S2` gave `0/25` `Δ>=0.25` (`bare_ipTM` up to `0.44`); `bb07_s1_1` (`0` contacts) passed `ReGlyco` (`0.0092`) | `BoltzGen` emitted invalid sugar `binding: all` & dropped `.cif` glycans; `Track S2` stripped `<=6 A` pocket side chains without `--ligand_mpnn_use_atom_context 1`; `ReGlyco` gate lacked `contacts_45 >= 8` | Drop `BoltzGen`; always pass `--ligand_mpnn_use_atom_context 1` on pocket-fixed LigandMPNN; pair `ReGlyco` with `glycan_contacts_45 >= 8` (Bucket 5, Bucket 6, Bucket 8). |
| `S2-05` | `2026-11-24` | `MC1` (`ipSAE_glycan`) | `_d0_glycan = 2.0 A` over `<10 A` PAE diluted `ipSAE_glycan` `~6x` | Top hits `bb02_s1_1` (`0.46`) and `bb02_s1_2` (`0.44`) maxed out at `ipSAE_glycan = 0.0600` vs `0.30–0.35` gate | Overly tight `d0 = 2.0 A` scaling against `< 10 A` PAE pairs + plan/code threshold drift (`0.65` vs `0.60`) | Use calibrated Dunbrack `ipSAE_min` (`PAE <= 10 A`) and reconcile plan/code gates pre-launch (Bucket 3). |
| `S2-07` | `2026-11-24` | Stage 2C `Chai-1` cross-oracle & `chai_hall` parity | `Chai-1` `5.3x` slower (`61.0 vs 11.5 s/step`) and flat (`0.16–0.25`) on `11/12` AF3 glyco finalists | `af3_hall` `11.49 s/step`, `4.59 GiB`, `best J=0.0723` vs `chai_hall` `60.98 s/step`, `~9.3 GiB`, `best J=0.0364`; `Chai-1` rejected `11/12` AF3 leads (`Δ <= +0.0355`) | `chai_hall` throughput bottleneck and cross-oracle divergence on unvalidated glyco poses | Use `af3_hall` as primary evolution engine and validate orthogonally via `tmol 0.2.0` + `ReGlyco` + `100 ns gmx MD` (Bucket 8). |

---

## Era 3 — Stage 2 Waves 3–9 Single-Domain Glyco & Dual-Site Pivot (`2026-11-25` to `2026-11-26`)

| ID | Date (UTC) | Wave / Context | Failure Mode / Bug | Quantitative Evidence & Symptom | Root Cause | Permanent Fix / Playbook Gate |
|---|---|---|---|---|---|---|
| `S2-08` | `2026-11-25` | `Wave 3` (`wave3_dryrun/`, `48` seqs) | `Arm 3B` (`RFD3` `bb05` motif scaffold) unfolded & drifted to bare CTLD | `Arm 3B` preserved `B26–43` (`0.03 A`) yet diffused scaffolds unfolded (`mono_rmsd = 7.84–19.96 A`) and bound bare CTLD (`141–196` contacts, `bare 0.26–0.55 > glyco 0.11–0.15`) | `RFD3` motif scaffolding failed to stabilize newly diffused bundle fold; retired `RFD3` | Drop `RFD3` (`2026-11-25` user decision); enforce strict monomer fold gate (`apo_pLDDT >= 85`, `apo_ca_rmsd <= 1.5 A`) (Bucket 2, Bucket 8). |

---

## Era 4 — Wave 10 Phase 1, Colab M2 Swarm, Recovery #1 & M2 Anchor Recovery (`2026-11-26` to `2026-11-28`)

| ID | Date (UTC) | Wave / Context | Failure Mode / Bug | Quantitative Evidence & Symptom | Root Cause | Permanent Fix / Playbook Gate |
|---|---|---|---|---|---|---|

---

## Era 5 — Wave 10 `DE-M1A`, `Batch-1` & `Dual-Evolved` Fusions, Intact `full994` & Polish (`2026-11-28`)

| ID | Date (UTC) | Wave / Context | Failure Mode / Bug | Quantitative Evidence & Symptom | Root Cause | Permanent Fix / Playbook Gate |
|---|---|---|---|---|---|---|

---

## Era 6 — Wave 10 Freeze, CTLD Cut-Scar Forensics, Wave 11 Redesign & Option C (`2026-11-28` to `2026-11-29`)

| ID | Date (UTC) | Wave / Context | Failure Mode / Bug | Quantitative Evidence & Symptom | Root Cause | Permanent Fix / Playbook Gate |
|---|---|---|---|---|---|---|
| `GOV-01` | `2026-11-27` – `2026-11-28` | Multi-Agent Orchestration (`AGENTS.md`, `HANDOFF.md`) | **Subagent `inherit`/`pro` alias mis-mapping** + **Thin Orchestrator violations** + chat-only state loss | Calling `inherit` in Execution mode copied `Hydrogen` instead of `gemini-4-neon-high`; legacy `pro` alias mapped to `hydrogen-tiered-xhigh`; Main running scripts/edits directly caused context drift & security/restart fragility | Model routing discrepancy between Plan Mode and Execution Mode; lack of hard pre-tool delegation gate and write-through checkpoints | *(Superseded `2026-12-21`:)* NEVER pass legacy `pro`/`flash`/`inherit` aliases — always pass explicit `gemini-helium-{low,medium,high}`, `gemini-4-neon-high`, or `gemini-4-carbon-high` matching `~/.gemini/agents/<role>/settings.json`; enforce **Thin Orchestrator Pre-Tool Gate** & **Write-Through Checkpoint Rule** (`docs/HANDOFF.md` `<=80` lines + `logs/audit_*.json` + local `git commit` at every transition) (`c362f6e`, Bucket 8). |

### `GEN-01` (`2026-12-03`) — Topological Aromatic/Sugar Ring Piercing in Backbone-Only Rigid-Body Docking
- **Symptom & Evidence:** Checking only backbone `N,CA,C,O` distances allowed sidechain heavy-atom overlaps (`< 0.3 Å`) to skewer aromatic/sugar rings (`r = 0.01–0.06 Å` locked through minimization & MD), causing `+250 to +300 kcal/mol` positive `VDWAALS` / `MMPBSA.py` `***` overflow.
- **Biophysical Trap:** Topological piercing induces artificial covalent-like catenation that invalidates unbinding kinetics (`k_off`) and binding free energy (`ΔG_bind`).
- **Mandatory Prevention:** Enforce `assert_no_ring_piercing_and_clashes()` (ring plane + polygon interior check across all aromatic/sugar rings, `0` cross-chain clashes `< 1.8 Å`) + single-frame post-min `MMPBSA.py` `VDWAALS < 0` pre-flight before queuing GPU MD.

### `GEN-02` (`2026-12-05`) — Silent Template-Sequence Fallback in MD Topology Builders
- **Failure Mode:** Silent template-sequence fallback (`if structure_cif is not None and structure_cif.is_file(): thread_design_seq(...) else: deepcopy(template_complex)`). When a remote compute node receives a missing or wrong-host CIF/PDB path, `is_file()` evaluates to `False` and the builder silently emits an unmutated template/benchmark control topology under the engineered design's name.
- **Mandatory Hard Gate:** (1) Always raise `FileNotFoundError` when an explicit CIF/PDB path does not exist on disk — never fall back silently; (2) always thread the target sequence whenever `design_seq != template_seq`; and (3) enforce a post-`tleap` ParmEd `100%` residue-by-residue `prmtop` sequence identity assertion (`parm_seq == expected_design_seq`, plus explicit banned-site WT invariants where applicable) before any MD launch (Bucket 8).

### `GEN-03` (`2026-12-05`) — Off-Axis Harmonic Trap / Unproductive Outer-Rim Shelf
- **Failure Mode:** Treating outer-rim binding energy purely as "recruitment" and gating only on a loose proximity threshold (e.g., `< 6 Å`) masks off-axis harmonic sub-wells (`d_eq ~ 7–10 Å`) where an outer loop makes more contacts in the parked non-reactive state than in the catalytically reactive state (`< 4.5–5.0 Å`). Such a misaligned harmonic trap is non-beneficial in all three ways: it permits entry into an unproductive pose, imposes an uphill elastic strain penalty (`+1–2 kcal/mol`) against reaching the reactive distance, AND resists product exit.
- **Mandatory Hard Gate:** Always quantify (1) equilibrium distance mode `d_eq` and attack-ready occupancy (`< 4.5 Å`), (2) elastic strain `-RT ln(P_reactive / P_peak)`, and (3) force direction `ΔContacts = Contacts(Parked 6.5–10.5 Å) − Contacts(Reactive < 5.0 Å)` per rim segment — rejecting or remodeling any outer loop with `ΔContacts > 0` (pulling substrate away from the reactive core) in favor of co-aligned loops (`ΔContacts <= 0`, `d_eq` directly on the catalytic/target site) (Bucket 3).

---

<!-- BEGIN generated-pending-index (scripts/check_memory_integrity.py) -->

## Appendix - Known Archive Gaps (generated, do not hand-edit)

Regenerate with `python3 scripts/check_memory_integrity.py --write-appendix`.
These are bookkeeping signposts, NOT post-mortems: no evidence or root cause is
asserted here. If you need the basis of one of these IDs, say it is unwritten and
ask the PI - do not reconstruct it.

No known gaps: every cited ID has a row and every row is bucketed.

<!-- END generated-pending-index -->
