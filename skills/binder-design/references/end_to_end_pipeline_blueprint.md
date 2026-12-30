# End-to-End De Novo Protein Binder Design Pipeline Blueprint (Target-Agnostic)

> **Reusable Execution Reference** for `binder-design` (`~/.gemini/skills/binder-design/SKILL.md`).
> Strictly target-agnostic: replace `<R1>`, `<R2>`, `<TARGET>`, and `<COMPLEX_REF>` with project-specific IDs in the target project's `config/gates_<ver>_locked.yaml` and `<project>/.agents/skills/<project>-design-lessons/`.

This blueprint captures a battle-tested, fail-closed 6-stage pipeline for discovering **monomeric binders** and **dual-interface / ternary receptor-complex mimics** ready for *E. coli* expression and Octet BLI testing, using **RFD4-Proteina + two-stage `mixedMPNN` + `tmol` FastRelax + AF2-Multimer + batched AF3 pre-screens + multi-seed Stage-4 AF3 + Rosetta/ReGlyco closure**.

```text
Stage 0: Intact Targets & Fixed-Geometry Lock (rec_CE_fixed + crystal conformer check)
   │
Stage 1: RFD4 Multi-CIF Generation -> Two-Stage mixedMPNN -> tmol FastRelax (ProcessPool)
   │
Stage 2: Orthogonal Fast Funnel (AF2 M1_BLIND + M2_IG[rm_ic=T] + rec_CE_fixed + cis/twist)
   │     -> Batched apo101 + 5-sample homod1 pre-screen  (>90% kill before Stage-4 AF3)
   │
Stage 3: Multi-Seed Stage-4 AF3 (5-seed holo, 5-seed homod5, 3-state binary deconv,
   │     intact commercial ECDs, paralogs) -> post-AF3 tmol -> Rosetta + ReGlyco
   │
Stage 4: GPU Fleet Throughput & Parity Audits (shared JAX cache, fixed buckets, OPTION_D 2/2)
   │
Stage 5: 3D N/C-Term Audit -> Expression Tagging -> Orthogonal BLI Sandwich -> Blinded AA-Only Order
```

---

## Stage 0 — Target & Complex Preparation

1. **Intact Full-Length Disulfide/Glycan-Intact ECDs:**
   - Use full, intact ectodomains with native disulfides preserved and zero unmitigated hydrophobic cut scars (`>= 3` buried hydrophobic residues or `ΔHydrophobic_SASA > 250 Å²`).
   - Record exact commercial assay constructs (including N-terminal leaders, C-terminal stalks, expression tags, and any extra N-glycan sequons absent from crystal structures) up front for Stage 3 intact validation.
2. **Multi-Receptor Fixed Relative Geometry Gate (`rec_CE_fixed`):**
   - For multi-receptor agonists or ternary mimics, **NEVER align each receptor chain individually** — independent alignment hides rotated, splayed, or compressed signaling geometries.
   - Define and lock a single joint multi-chain rigid-body reference metric (`rec_CE_fixed`) against the native ternary crystal complex, measuring:
     - **Joint multi-chain CA RMSD** (superpose both receptor chains together onto the crystal complex).
     - **Inter-receptor relative rotation angle** (degrees vs native).
     - **Center-of-mass (COM) shift** (Å) and **membrane-anchor / C-terminal distance delta** (Å).
   - Hash the reference PDB and geometry script into every scoring output JSON.
3. **Multi-Crystal Conformer Check (Early Budget Guard):**
   - When multiple native crystal complexes exist for the same receptor pair (e.g., Major Conformer A vs Minor Conformer B with a `10–25°` hinge rotation), verify early which conformer AF3 naturally converges to before committing large RFD4 backbone budgets to a minor conformer. Log the secondary conformer as diagnostic while gating strictly on the validated canonical signaling geometry.
4. **Separate Mandates from Assumptions:**
   - Write down **PI-mandated constraints** (e.g., `0-Cys`, `0` buried interface `His`, affinity policy, no pre-order MD) separately from **agent-assumed defaults** (e.g., length brackets, compactness preferences, scaffold families, rollout budgets) inside `config/gates_<ver>_locked.yaml`.
5. **Single-Source-of-Truth Gate Authority:**
   - Freeze all pass/fail thresholds in `config/gates_<ver>_locked.yaml`, stamp every scoring/audit JSON with `gates_version` + `gates_sha256` + clean-git commit, and auto-generate doc gate tables (`render_gates_doc.py --check`).

---

## Stage 1 — High-Throughput Backbone & Sequence Generation

1. **Single-Process Multi-CIF RFD4 Generation:**
   - Run RFD4-Proteina in **single-process multi-CIF mode** (amortizes model load and CUDA graph compilation across rollouts).
   - Default to **`medium` effort** for throughput unless benchmarked pilot runs justify `high`.
   - **No arbitrary length caps:** calibrate the AA length bracket empirically from the fold family and total buried interface surface area required (typical starting bands: **`~70–100 aa`** for single-receptor monomers; **`~130–170 aa`** for dual-interface ternary mimics; adjust after inspecting hydrophobic core volume and receptor span).
   - Maintain rotating multi-seed budgets and verify annotated input CIFs with shipped validators (`check_annotated_cif.py`, `inspect_cif.py`, CPU `get_dataset_from_cfg`) before GPU launch.
2. **Mandatory Two-Stage `mixedMPNN` (Preserves Interface Packing & Eliminates Surface Hydrophobicity):**
   - **Stage A — Interface (`<= 8 Å` to receptor):** Run **`LigandMPNN`** with full receptor atom and sidechain context (`--ligand_mpnn_use_atom_context 1 --ligand_mpnn_use_side_chain_context 1`) and sequence hygiene mask **`--omit_AA CPH`** (eliminates free `Cys`, steric/isomerization `Pro`, and pH-sensitive buried interfacial `His`; add `N-X-S/T` sequon filtering post-generation).
   - **Stage B — Core & Solvent-Exposed Surface:** Run **`SolubleMPNN`** with **`--fixed_residues` locking `100%` of Stage A interface residues** and `--omit_AA CPH`. This prevents surface hydrophobic patches and drastically cuts `apo 2×` homodimerization compared to unmasked `LigandMPNN`.
   - Always split multi-chain MPNN FASTAs on `[:/]` (never `replace(":", "")`) and verify parser parity on real `Target:Binder` strings.
3. **Mandatory Pre-Filter `tmol` FastRelax (Process-Isolated):**
   - **ALWAYS** run `tmol` FastRelax (`scope='all'`) **before** any covalent, energy, H-bond, solvation, hydrophobic patch, or physical filter; **save and reuse** the relaxed PDB across all downstream filters (never use `-out:file:score_only`, never fall back to raw ML coordinates — raise `FileNotFoundError` if missing).
   - **Concurrency invariant:** Run `tmol` workers via **`ProcessPoolExecutor` or isolated subprocesses — NEVER `ThreadPoolExecutor`** (`tmol` holds shared C++/CUDA state that is not thread-safe).
   - Enforce **two-stage peptide C–N bond integrity:** `[1.15, 1.60] Å` pre-relax (stage 1a geometric filter) and strict **`[1.20, 1.50] Å`** post-`tmol` relax, plus `0` backbone clashes `< 2.0 Å` and complete proline `CD` atoms.
4. **Sequence Hygiene Pre-Gate (Before Any Structure Prediction):**
   - Mature & fusion AA checks: `0 Cys`, `0 cis-Pro` (`|ω| < 90°`), `0 Pro-Pro`, `seq[0] != 'P'` (and `P2' != 'P'` for scarless cleavage), `0 N-X-S/T` sequons, bounded `trans-Pro` (per project waiver), `GRAVY <= 0.0`, isoelectric point outside the neutral precipitation band (`pI <= 6.3` or `pI >= 8.2`; acidic `[4.3, 6.3]` preferred for neutral/slightly acidic buffers), `Ala` fraction `<= 0.25`, max poly-Ala run `<= 3`.

---

## Stage 2 — High-Speed Orthogonal Pre-Filter Funnel (Before Multi-Seed AF3)

Kill **> 90%** of failed backbones in seconds-to-minutes before spending ~20 min/design on full Stage-4 multi-seed AF3:

1. **Fast Orthogonal AF2-Multimer Screen (`M1_BLIND` + `M2_IG`):**
   - Run **both** `M1_BLIND` (no binder template) and `M2_IG` (initial-guess with **`mask_template_interchain=True` / `rm_ic=True`** — **NEVER** `rm_ic=False`, which leaks artificial high scores onto non-binders and inert negative controls).
   - Explicit chain mapping (`target_chain='B'`, `binder_chain='A'`, `use_binder_template=True`, `rm_binder_seq=True`, `rm_binder_sc=True`).
   - Pair AF2 scoring with **`rec_CE_fixed`** (joint rigid-body receptor geometry) and **`0` cis/twisted peptide bonds** (`|ω| >= 150°` for non-Pro / all `trans`).
   - Run a GPU `jnp.linalg.svd(jnp.eye(4))` ABI smoke-check on AF2 workers at startup and hoist `mk_afdesign_model` outside design loops.
2. **Batched `apo101` + `homod1` Pre-Screen (Cheap Folding & Self-Dimer Kill):**
   - **`apo101` (single-seed monomer AF3):** Gate `pTM >= 0.75`, `pLDDT >= 85`, `CA RMSD <= 1.80 Å` (`<= 1.50 Å` Tier-1), `n_ss >= 3`, `ss_frac >= 0.55`, hydrophobic core fraction `>= 0.25`, `STGE <= 0.30`, `rg_norm <= 2.65`.
   - **`homod1` (single-seed 5-sample `apo 2×` homodimer AF3):** Kill any construct showing dimerization (`ipTM >= 0.25` or `ipSAE >= 0.30` in any sample) immediately before paying for full 5-seed Stage-4 AF3.
3. **Fail-Closed Parser Safety Invariants:**
   - Parse `ipsae.py` output strictly **by column header name** — NEVER by brittle positional column indices.
   - Assert **`len(asym) == 2`** on every homodimer output before reading pair metrics.
   - Avoid Python falsy traps when **`0.0` is a valid passing score**: write `val if val is not None else 99.0` (NEVER `val or 99.0`).

---

## Stage 3 — Full Multi-Seed Stage-4 AF3 + Physical Closure

Promote only Stage-2 survivors into full Stage-4 closure (all outputs stamped with `gates_sha256`, clean git commit, and `rec_CE_fixed` hash):

1. **5-Seed Unseen Holo / Ternary AF3:**
   - Fixed unseen seed panel (e.g., `[303, 404, 505, 606, 707]`), **strict protein-CA token slicing** (`glycan_chains=()`), exact `ipsae.py` `ipSAE_min` and LIS, `chain_pair_iptm`, `binder chain_iptm`, and `rec_CE_fixed` verification.
   - **ZERO automatic threshold relaxation:** overflow slots only from validated Tier-1 siblings.
2. **5-Seed `apo 2×` Homodimer Gate (`25/25` Samples):**
   - All 5 seeds × 5 samples = **25/25 samples** must pass **`ipTM < 0.25` AND `ipSAE_min < 0.30`**.
   - Single-seed `homod1` misses rare dimerizing modes; always close with full 5-seed `homod5`.
3. **3-State Binary Deconvolution (Dual-Receptor / Ternary Mimics):**
   - Run **Binary `<R1>` + Binary `<R2>` + Ternary** in **both AF3 and AF2-Multimer**.
   - Enforce **canonical pose RMSD `<= 5.0 Å`** (contact-residue RMSD plus receptor-epitope Jaccard overlap `J_rec` / paratope overlap `J_par` after receptor-core alignment) against the ternary complex.
   - Quarantine **`ZERO_BOTH`** (neither receptor binds cleanly in isolation — ternary-only mirage) and **`OFF_SITE_BINARY_ARTIFACT`** (binary pose jumps to a truncated tail or alternate face, e.g., `> 30 Å` displacement).
   - For multi-domain / hinged mimics, score receptor-epitope `J_rec` and contact-residue RMSD on the anchored receptor separately from full-chain binder RMSD so unanchored-domain hinging is not confused with epitope loss.
4. **Intact Commercial Target Validation:**
   - Validate across exact commercial assay constructs (including full N-leaders, C-stalks, and extra N-glycans omitted from crystals): pose RMSD vs Stage 2/3 `<= 2.00 Å` and `ipSAE_min >= 0.52`.
   - Re-check `rec_CE_fixed` on the intact ternary prediction and inspect glycan-tear / clash flags.
5. **Paralog Selectivity Panel:**
   - Run multi-seed glycosylated AF3 against closely related off-target paralogs (hard kills on cross-pathway signaling paralogs, soft Pareto tracking on same-pathway paralogs).
6. **Post-AF3 `tmol` FastRelax + Rosetta Physics + `ReGlyco`:**
   - Run `tmol` FastRelax on top AF3 structures, save `<id>_af3_tmol_relaxed.pdb`, and compute Rosetta physics on those exact relaxed coordinates: `dG/dSASA <= -1.50` (`-2.00` Tier-2), `dSASA >= 1000 Å²`, `af3_sc >= 0.58`, `buns_vsasa <= 4`, `ia_dUnsat <= 6`, `SAP <= 50.0`, `SAP/L < 0.40`.
   - Attach complex N-glycans (e.g., `A2G2S2`) using **`ReGlyco --rotamers --require-clash-free`** after programmatic Asn-position assertions verifying exact renumbering (`rc == 0` and `clash_status == 'clash_free'`).
7. **Surgical Terminal Relocation (When Needed):**
   - If both native termini point into the receptor interface, clash complex glycans, or orient toward the plasma membrane, apply **circular permutation (CP)** or add a short **C-terminal buttress helix** to relocate the terminus into a solvent-exposed outward cone.
   - **Always re-validate in AF3 with the actual expression-tag / linker sequence attached** before locking the construct.
8. **Sequence-Level Deduplication & Cluster Cap:**
   - Deduplicate strictly by **exact mature AA sequence** across all candidate IDs before locking any plate (catches renamed/re-scored aliases).
   - Enforce `TM-score >= 0.65` structural cluster diversity caps (e.g., `<= 2` constructs/cluster) and exact `+ctl`/`-ctl` parity via `pytest tests/test_control_symmetry.py`.

---

## Stage 4 — GPU Fleet Throughput & Audit Discipline

1. **Eliminate Compilation & Startup Waste:**
   - Configure a **persistent shared JAX compilation cache** (`JAX_COMPILATION_CACHE_DIR`) per GPU architecture.
   - Use **fixed AF3 `--buckets`** matching the project's token-length tiers so Pairformer graphs compile once and reuse across hundreds of inferences.
   - Keep RFD4 in **single-process multi-CIF mode**; launch child GPU workers with `start_new_session=True` and clean up via `os.killpg` on timeout/abort.
   - Compute peak VRAM (`weights + bs × L^2 × pair_dim`) before choosing GPU tier or batch size; never reserve `--high-mem`/`80 GB` when `L <= 700` tokens.
2. **Queue-Driven Cost-Aware Placement & Safe Transfers:**
   - Route all GPU jobs through a **wake-on-exit queue dispatcher** (zero hardcoded GPU IDs, zero busy-poll crons, never kill or touch foreign users' GPU processes on shared nodes).
   - Stream large run directories over SSH using **`tar+zstd`** or **`tar+gzip -1`** (never raw `rsync` over high-latency WAN links).
   - Decouple GPU compute exit (`rc == 0`) from post-run transfer/summary retries so a network glitch never re-runs paid GPU compute.
3. **Dual-Host Parity & Lossless Archive Rules:**
   - Require **`2/2` pre/post `OPTION_D` dual-host parity audits** (two independent high-tier auditors verifying inputs, `gates_sha256`, clean git commit, and raw metrics on real artifacts) before launching or locking expensive waves.
   - Before deleting ANY ephemeral/cloud compute directory, complete a **lossless `cloud -> work` archive** verified by **`zstd -t` integrity check + exact SHA-256 + file-union parity manifest**.

---

## Stage 5 — Expression Tagging, Orthogonal BLI Sandwich & Minimal Blinded AA-Only Handover

1. **3D Structural N-/C-Term Audit (Mandatory Before Choosing Any Tag):**
   Measure on the **holo / intact ternary complex** for every construct:
   - Terminal residue `rASA` (flag **`rASA < 0.25`** as tucked/buried).
   - Minimum heavy-atom distance to each receptor **and** complex N-glycans.
   - 3D exit-vector cone (outward solvent vs interface/glycan/membrane).
   - Membrane-normal `Z` coordinate (avoid pointing tags toward the plasma membrane for cell assays).
   - **Fusion `pI` shift:** compute both mature `pI` and tag-fusion `pI`; flag any construct whose acidic chaperone tag pulls a basic protein into the neutral precipitation band **`[6.3, 8.2]`** (specify elevated purification/cleavage buffer pH, e.g., **Tris pH 8.0–8.5**).
2. **Default Wet-Lab Expression Tag (`His6-SUMO` + Scarless Cleavage):**
   - **Default:** Standard **N-terminal `His6-SUMO` (`10His-SUMO` / `N-His6-Smt3`) with `SENP2 / Ulp1` cleavage** prior to BLI.
     - Benefits: scarless native N-terminus after `GG`, uniform 5'-mRNA translation initiation, strong solubility chaperone, and complete removal of terminal/glycan steric clashes before binding assays.
     - Requirements: strictly **N-terminal** SUMO; enforce **`seq[0] != 'P'`** (and ideally `P2' != 'P'`).
     - Handling flags: for tightly tucked N-termini (`rASA < 0.25`), note *extended cleavage incubation or optional `2–3 aa` `GS/GSG` spacer before residue 1*; for basic proteins shifted near neutral `pI` by acidic SUMO, specify *Tris pH 8.0–8.5* buffer.
3. **Direct Uncleaved His-Tag Rules (Only If Protease Cleavage Is Skipped):**
   - **AVOID:** bare N-terminal `MHHHHHHGGGSGGGS-` (empirically high *E. coli* expression dropout), `MGSSHHHHHH` (BL21 α-N-gluconoylation artifact), and short 2-aa `-GSHHHHHH` (poor Ni-NTA accessibility).
   - **PREFER:** **C-terminal `-GGGSGGGSHHHHHH`** (8+ aa flexible spacer; immune to N-terminal gluconoylation and acts as a full-length IMAC filter) whenever the C-terminus clears receptors and glycans; if N-terminal placement is unavoidable, use a rigid hydrophilic helical acidic-balanced spacer (`MHHHHHHGSEEEKKKEEEKKK-`) checked for `pI` and AF3 compatibility.
   - Always **EDTA-strip leached `Ni2+`** before BLI, and **never** run His-tagged analytes against His-tagged receptors on `HIS1K`/`Ni-NTA` sensors.
4. **Orthogonal Dual-Receptor BLI Sandwich Rule:**
   - The two receptors MUST carry **orthogonal capture tags** (e.g., **`Fc`** on `<R1>` + **non-`Fc` `Biotin` or `His`** on `<R2>`) so **both** forward (`<R2> -> Binder -> <R1>`) and reverse (`<R1> -> Binder -> <R2>`) ternary sandwiches run with **zero sensor cross-talk** — mandatory for distinguishing cooperative, sequential, and single-arm binders.
   - Keep commercial WT ligand controls (tag-free) and PBS blanks on the open plate layout.
5. **Minimal Blinded AA-Only Wet-Lab Handover Package:**
   - **AA-only rule:** Deliver **amino-acid sequences ONLY** (bare mature AA + reference fusion AA); **ZERO DNA sequences, ZERO codon optimization, ZERO restriction-site inserts**.
   - **Blinding hygiene:** Assign short target-category IDs (`A##` = R1-only, `T##` = R2-only, `B##` = dual-target mimic). Embed the positive control seamlessly inside the appropriate category with a **separate PI-only unblinding key** (`.xlsx`, `.tsv`, `.json`).
   - **Zero-leak automated verification:** Scan EVERY blinded deliverable — **including unzipped `.xlsx` XML sheets, sharedStrings, workbook properties, and comments** — confirming `0` leaks of internal construct IDs, PDB codes, control labels, origin wells, or dropped candidates.
   - **Spreadsheet usability:** Enable `wrap_text=True`, monospace font for AA columns, and auto-calculated row heights in `.xlsx` so sequences never clip.
   - **Minimal concise instructions:** Include only essential handling notes (cleavage enzyme, tucked N-term note, basic-`pI` buffer note, orthogonal sandwich pairing). Leave routine lysis/buffer recipes to the wet-lab team unless explicitly requested.

---

## Quick Launch Checklist (Copying This Pipeline to a New Project)

- [ ] Stage 0: Full-length intact ECDs verified (0 cut scars); `rec_CE_fixed` hashed; commercial intact sequences + extra N-glycans recorded; `config/gates_<ver>_locked.yaml` frozen; mandates separated from assumptions.
- [ ] Stage 1: Single-process multi-CIF RFD4 (`medium` effort, empirical AA band); two-stage `mixedMPNN` (`LigandMPNN` `<= 8 Å` + `SolubleMPNN` locked interface, `--omit_AA CPH`); `tmol` FastRelax via `ProcessPoolExecutor` saved & reused; two-stage C–N + hygiene pass.
- [ ] Stage 2: AF2 `M1_BLIND` + `M2_IG` (`rm_ic=True`) + `rec_CE_fixed` + `0` cis/twist; batched `apo101` + 5-sample `homod1` (header-parsed `ipsae.py`, `len(asym)==2`, `is not None` guards).
- [ ] Stage 3: 5-seed holo AF3 + 5-seed `homod5` (`25/25`) + 3-state binary deconv (`<= 5 Å`) + intact commercial ECDs + paralogs + post-AF3 `tmol` + Rosetta + `ReGlyco --require-clash-free` + exact mature-AA dedup.
- [ ] Stage 4: Shared JAX cache, fixed AF3 `--buckets`, queue dispatcher, `tar+zstd` SSH transfers, `2/2` `OPTION_D` audits, verified `zstd -t` + file-union archive parity before any cloud delete.
- [ ] Stage 5: 3D N/C-term + `pI` audit; `His6-SUMO` + `SENP2/Ulp1` default (or C-term 8+ aa His spacer); orthogonal BLI receptor tags; blinded AA-only order (`0` DNA, `0` unzipped `.xlsx` XML leaks) + separate PI-only unblinding key.
