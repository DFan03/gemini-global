# Site Evidence Ledger Build, Sync & Audit Workflow

This guide specifies the end-to-end procedure for bootstrapping, incrementally updating, reconciling contradictions, and verifying `reference/site_confidence_ledger.json` and `visuals/<project>_site_evidence_3d.html`.

---

## Phase 1 — Initial Bootstrapping (Before Design Wave 1)

1. **Initialize Sequence & Structural Coordinates**
   - Anchor residue indexing to one canonical mature sequence and reference coordinate file (`reference_structure` in `site_ledger_schema.json`).
   - Populate `position` (1-based integer), `wt_aa` (1-letter code), and functional `region` (e.g., `active_site`, `substrate_pocket`, `pro_cap_interface`, `surface_scaffold`, `allosteric_hinge`).

2. **Ingest Pillar 1 (MSA Conservation)**
   - Compute per-site MSA metrics from the curated homolog alignment: `wt_freq`, `shannon_entropy`, `top_variants[]` (residue + frequency), and `coevolution_partners[]`.
   - Flag immutable catalytic or structural-core positions (`wt_freq >= 0.95`) for Tier 1 freeze protection unless explicit engineering goals dictate otherwise.

3. **Ingest Pillar 2 (Quote-Verified Literature & FTO SAR)**
   - Populate `literature_evidence[]` with verbatim quotes, source identifiers (DOI/PMID/patent ID), tested substitutions, and directional effects (`beneficial`, `neutral`, `deleterious`, `patent_restricted`).
   - Never paraphrase unverified claims; every record must carry an exact text quote and source tag.

4. **Ingest Pillar 3 (Multi-State Structural Contacts)**
   - Extract heavy-atom contact shells (`<= 4.5 Å` or `<= 6.0 Å` cutoff) across all baseline states (`apo`, `holo`/substrate-bound, `pro_cap`/complex, or homodimer/off-target states) into `structural_contacts`.
   - Record distance deltas across states so gating/hinge residues are visible before running mutagenesis.

5. **Validate Initial Ledger**
   - Validate `reference/site_confidence_ledger.json` against `resources/site_ledger_schema.json` using `jsonschema` before Wave 1 compute begins.

---

## Phase 2 — Incremental Wave-by-Wave Patching (Zero Hand-Copying)

Never copy computational or assay numbers by hand. Run a deterministic Python sync script (`scripts/sync_site_evidence_map.py`) after each compute or wet-lab wave:

1. **Automated Extraction from Raw Artifacts**
   - **Structure / AF3 / Docking Metrics:** Parse raw `summary.json` / `metrics.tsv` files directly for every design (passing AND failing) and map mutated positions to `md_outcomes_pass[]` or `md_outcomes_fail[]` with exact metric snapshots and artifact paths.
   - **Pre- vs. Post-Catalysis Energy Decomposition (`idecomp=1`):** Parse MM-GBSA per-residue decomposition outputs for both `State 1` (substrate/pre-catalysis) and `State 3` (product/post-catalysis):
     - `md_energy_pre_kcal`: mean total per-residue binding/interaction energy in `State 1` (`kcal/mol`).
     - `md_energy_post_kcal`: mean total per-residue energy in `State 3` (`kcal/mol`).
     - `md_energy_delta_turnover_kcal`: `md_energy_post_kcal - md_energy_pre_kcal` (positive or negative shift signaling whether a site stabilizes product release vs. creates a turnover/product-inhibition trap).
   - **Wet-Lab Data:** Parse raw assay TSV/CSV tables into `wetlab_outcomes[]` with construct ID, assay condition, measured value, WT fold-change, and pass/fail flag.

2. **Recompute `confidence_score` and `action_tier`**
   - Update `confidence_score` (`0–100`) and map strictly to the 4-tier rubric:
     - `>= 80` -> `1` (`Tier 1: Proven / Hard-Freeze or Validated`)
     - `50–79` -> `2` (`Tier 2: Strong Causal Signal — Test & Hedge`)
     - `25–49` -> `3` (`Tier 3: Conflicting/Weak — Confidence < 50 -> Trust MD & AF3`)
     - `< 25` -> `4` (`Tier 4: Refuted / DOA — Counterexample Recorded`)
   - Update `design_cards[]` with active leads, benchmark controls, and rejected constructs so the HTML summary cards stay synchronized with site-level records.

3. **Atomic Write-Through**
   - Write `reference/site_confidence_ledger.json` atomically (`temp file -> validate -> os.replace`) and stamp `updated_utc` + `sync_audit`.

---

## Phase 3 — Contradiction Resolution Protocol

Whenever new MD, AF3, or wet-lab evidence refutes an earlier hypothesis, literature claim, or candidate mutation:

1. **Append Counterexample (`0` Silent Drops):** Add the failing variant and quantitative failure reason (`metric`, `threshold`, `artifact_path`) to `md_outcomes_fail[]` or `wetlab_outcomes[]`.
2. **Downgrade Tier & Score:** Lower `confidence_score` below `25` (or `25–49` if partial/conditional) and set `action_tier = 4` (`Refuted`) for disproven claims.
3. **Strip Stale Contradicted Prose from `statement_summary`:**
   - Re-write `statement_summary` so it states the current physical reality concisely (e.g., *"Tested X->Y in Wave 4; failed product release (+3.2 kcal/mol turnover trap) — superseded older beneficial claim"*).
   - Run an automated contradiction regex/keyword sweep across every site's `statement_summary` to ensure no orphaned prose still recommends a Tier-4/refuted substitution or invalidated mechanism.

---

## Phase 4 — Offline 3D HTML Generation & Headless Chrome Verification

1. **Zero-Parity-Diff Build (`parity_diffs == 0`)**
   - The sync script reads the validated `reference/site_confidence_ledger.json` and injects the exact serialized JSON payload plus an inline `3Dmol.js` bundle and reference PDB/mmCIF string directly into `visuals/<project>_site_evidence_3d.html`.
   - Zero `<script src="http...">`, zero `<link href="http...">`, zero `fetch()` calls to external hosts.
   - Implement the interactive coloring selector for all 6 required dimensions:
     - `Confidence` (`confidence_score`)
     - `Conservation` (`conservation.wt_freq`)
     - `Pre-Catalysis Energy` (`md_energy_pre_kcal`)
     - `Post-Catalysis Energy` (`md_energy_post_kcal`)
     - `ΔTurnover` (`md_energy_delta_turnover_kcal`)
     - `Action Tier` (`action_tier`)
   - Bind residue click events (on both the 3D canvas and searchable site table) to a detail drawer rendering all 5 pillars, plus a tab/section for `design_cards[]`.

2. **Mandatory Post-Sync Audit & Headless Chrome Gate**
   - Run an automated Python + headless Chrome check on every build:
     - **JSON Parity:** Extract the embedded JSON blob from `visuals/<project>_site_evidence_3d.html` and assert deep equality against `reference/site_confidence_ledger.json` (`parity_diffs == 0`).
     - **External URL & Numeric Hygiene:** Assert `0` `http://`/`https://` resource URLs and `0` literal `NaN`/`undefined` strings in JSON/HTML.
     - **Stale Prose Sweep:** Assert `0` stale contradicted prose matches on Tier-4 sites.
     - **Headless Chrome DOM Smoke Test:** Open `file:///.../visuals/<project>_site_evidence_3d.html` in headless Chrome (`--headless --dump-dom` or Playwright/Selenium), assert `0` `console.error` / `pageerror` exceptions, confirm the 3D `<canvas>` mounts with non-zero bounding box, cycle all 6 coloring dropdown options, click a residue to verify the evidence drawer populates, and verify `design_cards[]` render cleanly.
