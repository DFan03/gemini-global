---
name: evidence-map-builder
description: Build and maintain a single-source-of-truth, per-residue protein engineering evidence ledger integrating MSA conservation, quote-verified literature/FTO SAR, multi-state structural contacts, State-1/State-3 MD energy decomposition and AF3 passes/failures, and wet-lab assays into a zero-parity-diff offline 3D HTML map.
---

# Evidence Map Builder Skill

## When to Invoke
Invoke whenever an iterative protein, enzyme, antibody, or binder engineering project requires a living, per-residue knowledge base that fuses evolutionary conservation, literature/patent SAR, structural contacts, iterative computational outcomes (both passes AND failures), and wet-lab measurements into an authoritative JSON ledger and interactive offline 3D structure map.

- Schema template: [resources/site_ledger_schema.json](resources/site_ledger_schema.json)
- Build, sync, and audit workflow: [references/ledger_schema_and_sync.md](references/ledger_schema_and_sync.md)

## The 5 Evidence Pillars per Residue
Every tracked position (`position`, `wt_aa`, `region`) synthesizes five orthogonal pillars:

1. **Evolutionary Conservation (`conservation`)**: MSA residue frequencies, wild-type conservation fraction, allowed natural substitutions, and co-evolution couplings.
2. **Quote-Verified Literature & Patent/FTO SAR (`literature_evidence[]`)**: Verbatim-verified published mutations, kinetic/stability effects, and freedom-to-operate (FTO) or prior-art constraints.
3. **Multi-State Structural Contacts (`structural_contacts`)**: Interface and shell interactions across `apo`, `holo`/substrate-bound, and `pro-cap`/complex or off-target states.
4. **Iterative Computational Outcomes (`md_outcomes_pass[]`, `md_outcomes_fail[]`, `md_energy_*`)**:
   - AlphaFold3 / multimer / docking / catalytic geometry verdicts across all tested variants.
   - **Pre- vs. Post-Catalysis (`State-1` vs. `State-3`) per-residue energy decomposition (`idecomp=1`)**: `md_energy_pre_kcal`, `md_energy_post_kcal`, and `md_energy_delta_turnover_kcal` (`post - pre`) to expose sticky product-inhibition traps early.
5. **Wet-Lab Assay Results (`wetlab_outcomes[]`)**: Measured expression, activity, conversion, selectivity, and stability outcomes tied to specific variants and assays.

## Non-Negotiable Laws

### 1. Zero-Survivorship-Bias Law
- Log **100% of BOTH passes AND failures** (`0` silent drops) in `md_outcomes_pass[]`, `md_outcomes_fail[]`, and `wetlab_outcomes[]`.
- NEVER graduate an observed pattern into a design rule or constraint until it is cross-validated against every recorded failure, MSA conservation profile, and published SAR entry.
- Whenever a later wave refutes a prior hypothesis or mutation, preserve the failure record permanently and strip the obsolete claim from `statement_summary`.

### 2. 4-Tier Actionable Confidence Rubric
Score each site `0–100` (`confidence_score`) and assign `action_tier` using the weight of concordant evidence:

| Tier | Score Range | Meaning & Action Policy |
| :--- | :--- | :--- |
| **Tier 1** | `>= 80` | **Multi-evidence proven:** Hard-freeze essential catalytic/structural anchors or promote validated hotspots. |
| **Tier 2** | `50–79` | **Strong causal signal:** Supported by consistent in-silico physics or single-paper SAR — test with hedges and controls. |
| **Tier 3** | `25–49` | **Conflicting or weak evidence:** **`Confidence < 50 -> Trust MD & AF3 over speculation`**. Do not extrapolate unverified prose. |
| **Tier 4** | `< 25` / Refuted | **Disproven / DOA:** Explicitly mark refuted with failing counterexamples so teams never re-test dead ends. |

### 3. Zero-Parity-Diff Sync Architecture (`parity_diffs == 0`)
- Maintain **one authoritative JSON**: `reference/site_confidence_ledger.json` (validated against [resources/site_ledger_schema.json](resources/site_ledger_schema.json)).
- Maintain **one deterministic sync script** (project `scripts/` tool) that parses raw pipeline outputs (`summary.json`, `idecomp=1` decomposition tables, assay TSVs), updates `reference/site_confidence_ledger.json`, and regenerates the self-contained offline 3D viewer `visuals/<project>_site_evidence_3d.html`.
- **Viewer requirements (`visuals/<project>_site_evidence_3d.html`):**
  - Strictly self-contained, **zero CDN / zero external URLs** (inline `3Dmol.js` and embedded ledger JSON).
  - Live 3D coloring dropdown supporting all six modes: **`Confidence`**, **`Conservation`**, **`Pre-Catalysis Energy`**, **`Post-Catalysis Energy`**, **`ΔTurnover`**, and **`Action Tier`**.
  - Clickable 3D residues and table rows opening a per-residue evidence drawer displaying all 5 pillars (`pass` + `fail` lists, `idecomp=1` energies, literature quotes, wet-lab assays).
  - Interactive `design_cards[]` panel summarizing active leads, controls, and rejected variants.

### 4. Mandatory Post-Sync Audit Gate
After **every** wave update, run automated verification before declaring the map current:
1. **Schema & Parity Check:** `parity_diffs == 0` between `reference/site_confidence_ledger.json` and the JSON embedded in `visuals/<project>_site_evidence_3d.html`; valid against `site_ledger_schema.json`.
2. **Offline & Data Hygiene:** `0` external `http://`/`https://` URLs, `0` `NaN`/`undefined` values in serialized data or DOM text, `0` JS console/runtime errors in headless Chrome.
3. **Prose Contradiction Sweep:** `0` stale contradicted prose strings remaining in `statement_summary` for any Tier-4/refuted mutation or disproven mechanism.
4. **Source Traceability:** All computational and wet-lab values trace programmatically to raw `summary.json`, `idecomp=1`, or assay files (`0` hand-copied metrics).
