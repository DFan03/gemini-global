---
name: evidence-map-builder
description: Build and maintain a single-source-of-truth, per-residue protein engineering evidence ledger integrating MSA conservation, quote-verified literature/FTO SAR, multi-state structural contacts, State-1/State-3 MD energy decomposition and AF3 passes/failures, and wet-lab assays into a zero-parity-diff offline 3D HTML map.
---

# Evidence Map Builder Skill

## When to Invoke
Invoke whenever an iterative protein, enzyme, antibody, or binder engineering project needs a single-source-of-truth, per-residue knowledge table integrating evolutionary conservation, literature/patent SAR, multi-state structural contacts, iterative computational outcomes (both passes AND failures), and wet-lab measurements into a living JSON ledger and interactive offline 3D structure map.

- Authoritative JSON Schema: [resources/site_ledger_schema.json](resources/site_ledger_schema.json)
- Detailed build, sync, contradiction-cleanup, and verification workflow: [references/ledger_schema_and_sync.md](references/ledger_schema_and_sync.md)

## The 5 Evidence Pillars per Residue
Every position record (`position`, `wt_aa`, `region`) synthesizes five orthogonal evidence pillars:

1. **Evolutionary Conservation (`conservation`)**
   - Multiple-sequence alignment (MSA) wild-type frequency (`wt_freq`), Shannon entropy, allowed natural variants (`top_variants[]`), and co-evolutionary couplings (`coevolution_partners[]`).
   - Distinguishes immutable catalytic/core scaffolds from evolutionarily tolerant plasticity zones.
2. **Quote-Verified Literature & Patent/FTO SAR (`literature_evidence[]`)**
   - Exact verbatim quotes tied to DOI/PMID/patent IDs (`source_id`), tested substitutions, directional effects, and freedom-to-operate (`fto_status`).
   - Prevents unverified paraphrasing and flags prior-art or patent-encumbered positions up front.
3. **Multi-State Structural Contacts (`structural_contacts`)**
   - Heavy-atom contact shells across `apo`, `holo`/substrate-bound, and `complex_or_procap` states (`is_interface`, `min_distance_angstrom`, `partner_residues[]`).
   - Exposes state-dependent gating switches, cryptic pockets, and off-target dimerization contacts.
4. **Iterative Computational Outcomes (`md_outcomes_pass[]`, `md_outcomes_fail[]`, `md_energy_*`)**
   - Structured records for every AlphaFold3, docking, catalytic geometry, and MD evaluation—explicitly logging both passes and failures with exact artifact paths.
   - **Pre- vs. Post-Catalysis (`State-1` vs. `State-3`) per-residue energy decomposition (`idecomp=1`)**:
     - `md_energy_pre_kcal`: State-1 (substrate/pre-catalysis) per-residue MM-GBSA interaction energy.
     - `md_energy_post_kcal`: State-3 (product/post-catalysis) per-residue MM-GBSA interaction energy.
     - `md_energy_delta_turnover_kcal`: `post - pre` energy shift to detect product-retention or turnover-inhibition traps before wet-lab synthesis.
5. **Wet-Lab Assay Results (`wetlab_outcomes[]`)**
   - Variant-specific experimental readouts (activity, conversion, expression, thermostability, selectivity), WT fold-change, pass/fail status, and raw assay file provenance.

## Non-Negotiable Laws

### 1. Zero-Survivorship-Bias Law
- Log **100% of BOTH passes AND failures** (`0` silent drops) across `md_outcomes_pass[]`, `md_outcomes_fail[]`, and `wetlab_outcomes[]`.
- NEVER graduate an observed correlation into a project "design law" until cross-validated against every recorded failure, MSA conservation profile, and published SAR entry.
- Preserve every failed variant permanently as an explicit counterexample so future waves never re-test disproven hypotheses.

### 2. 4-Tier Actionable Confidence Rubric
Assign each residue a quantitative `confidence_score` (`0–100`) and discrete `action_tier` (`1–4`):

| Tier | `confidence_score` | Evidence Standard & Decision Policy |
| :--- | :--- | :--- |
| **Tier 1** | `>= 80` | **Multi-evidence proven:** Concordant MSA, structure, MD/AF3, and/or wet-lab data — hard-freeze critical anchors or promote validated hotspots. |
| **Tier 2** | `50–79` | **Strong causal signal:** Consistent physics/MD mechanism or single-paper SAR — test experimentally with matched hedges and controls. |
| **Tier 3** | `25–49` | **Conflicting or weak evidence:** **`Confidence < 50 -> Trust MD & AF3 over speculation`**. Never let unverified prose override trajectory physics. |
| **Tier 4** | `< 25` / Refuted | **Disproven / DOA:** Explicitly marked refuted with failing counterexamples; excluded from candidate generation. |

### 3. Zero-Parity-Diff Sync Architecture (`parity_diffs == 0`)
- Maintain **one authoritative JSON** at `reference/site_confidence_ledger.json` conforming strictly to [resources/site_ledger_schema.json](resources/site_ledger_schema.json).
- Maintain **one deterministic sync script** (`scripts/sync_site_evidence_map.py`) that parses raw upstream artifacts (`summary.json`, `idecomp=1` decomposition CSV/TSVs, assay spreadsheets), updates `reference/site_confidence_ledger.json` atomically, and rebuilds the self-contained offline 3D HTML viewer at `visuals/<project>_site_evidence_3d.html`.
- **Mandatory Offline 3D Viewer Features (`visuals/<project>_site_evidence_3d.html`):**
  - Strictly zero CDN / zero external network dependencies (inline `3Dmol.js` + embedded coordinate file + embedded authoritative ledger JSON).
  - Live 3D coloring dropdown supporting all 6 views:
    1. `Confidence` (`confidence_score`)
    2. `Conservation` (`conservation.wt_freq`)
    3. `Pre-Catalysis Energy` (`md_energy_pre_kcal`)
    4. `Post-Catalysis Energy` (`md_energy_post_kcal`)
    5. `ΔTurnover` (`md_energy_delta_turnover_kcal`)
    6. `Action Tier` (`action_tier`)
  - Clickable 3D residues and filterable residue table opening an interactive per-residue evidence drawer covering all 5 pillars.
  - Synchronized `design_cards[]` gallery displaying active leads, benchmark controls, and rejected variants.

### 4. Contradiction Cleanup & Mandatory Post-Sync Audit Gate
Whenever new wave data overturns an earlier assumption, execute the contradiction-cleanup protocol:
- Append the failing variant and reason to `md_outcomes_fail[]` or `wetlab_outcomes[]` (`0` silent drops).
- Downgrade `confidence_score` and `action_tier` (to Tier 4 `< 25` when disproven).
- Rewrite `statement_summary` to state the current verified mechanism and strip every stale contradicted claim before rebuilding the HTML.

Run and pass all 4 post-sync checks after **every** wave before reporting completion:
1. **Parity (`parity_diffs == 0`):** Deep-compare the JSON embedded in `visuals/<project>_site_evidence_3d.html` against `reference/site_confidence_ledger.json` and validate against `site_ledger_schema.json`.
2. **Offline & Numeric Hygiene:** Confirm `0` external `http://`/`https://` URLs and `0` `NaN`/`undefined` values across JSON and HTML.
3. **Stale Prose Audit:** Confirm `0` stale contradicted prose strings in `statement_summary` on Tier-4/refuted sites.
4. **Headless Browser Smoke Test:** Render `visuals/<project>_site_evidence_3d.html` in headless Chrome with `0` console/page errors, verifying 3D canvas mount, all 6 coloring dropdown states, residue drawer click-through, and `design_cards[]` rendering.

## Pillar-to-Schema Quick Reference
| Pillar | Primary JSON Fields | Authoritative Source Input |
| :--- | :--- | :--- |
| 1. Conservation | `conservation` (`wt_freq`, `shannon_entropy`, `top_variants[]`) | Curated MSA frequency & co-evolution table |
| 2. Literature & FTO | `literature_evidence[]` (`source_id`, `quote`, `fto_status`) | Verbatim paper/patent extraction |
| 3. Multi-State Contacts | `structural_contacts` (`apo`, `holo`, `complex_or_procap`) | Reference crystal/AF3 coordinate shells |
| 4. MD / AF3 & `idecomp=1` | `md_outcomes_pass[]`, `md_outcomes_fail[]`, `md_energy_*` | Raw `summary.json`, State-1/State-3 `idecomp=1` CSV |
| 5. Wet-Lab Assays | `wetlab_outcomes[]` (`assay`, `measured_value`, `status`) | Verified experimental assay TSV/CSV |
| Synthesis & UI Cards | `confidence_score`, `action_tier`, `statement_summary`, `design_cards[]` | Deterministic sync script (`scripts/sync_site_evidence_map.py`) |

## Wave Update Checklist
1. Parse raw compute (`summary.json`, `idecomp=1` State-1/State-3 tables) and wet-lab TSVs via Python (never hand-copy numbers).
2. Recompute `md_energy_delta_turnover_kcal`, `confidence_score`, and `action_tier` across all modified positions.
3. Run contradiction sweep on `statement_summary` for any newly failed or downgraded positions.
4. Validate `reference/site_confidence_ledger.json` against [resources/site_ledger_schema.json](resources/site_ledger_schema.json).
5. Regenerate `visuals/<project>_site_evidence_3d.html` and run the 4-point Post-Sync Audit Gate (`parity_diffs == 0`).
