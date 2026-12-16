# Wet-Lab Handover, Expression Realism & Validation Checklist

Use this checklist before finalizing any engineered enzyme sequence for gene synthesis and experimental screening. Computational winners fail at the bench most often due to pro-peptide misfolding, cleavage-site stalling, misplaced affinity tags, `pI`/solubility mismatches, or biased assay comparisons—not active-site physics alone.

---

## 1. Zymogen & Pro-Peptide Maturation Cassette Audit
Many extracellular or aggressive enzymes require an N- or C-terminal pro-peptide chaperone for soluble folding and auto-inhibition prior to activation.
- [ ] **Intact Pro-Peptide Chaperone:** Retain the native folding pro-peptide (with any validated stability/cleavage-enhancing pro-domain edit) and model the full zymogen (`pro-cap + mature enzyme`) in 2-state AF3 (`active + zymogen`) to verify the pro-cap still shields the catalytic cleft until activation.
- [ ] **Protease Cleavage-Junction Audit (`P1'–P2'`):**
  - Inspect the exact residues immediately downstream of the maturation protease scissile bond (`P1'`, `P2'`, `P3'`).
  - If an N-terminal design mutation alters `P1'` or `P2'` away from the protease's preferred motif (e.g., replacing a small/polar `P1'` with a bulky, acidic, or constrained residue), **flag it as a slow-cleavage risk**.
  - Include **fast-vs-slow cleavage pilot constructs** or **zero-overhang vs retained-stub controls** (e.g., comparing native `P1'–P2'` with an engineered `GP-` or `GS-` linker stub modeled explicitly in MD) rather than assuming 100% quantitative protease processing.
  - Validate that any retained N-terminal cloning/cleavage overhang neither occludes the active site nor clashes with the bound macromolecular substrate.

---

## 2. Bound-Complex Tag Placement & Purification Strategy
Never tack a `6×His` or `10×His` tag onto an arbitrary terminus without checking the **substrate-bound 3D holo complex** and **net construct `pI`**.
- [ ] **Terminal-to-Substrate Proximity Audit:**
  - Measure minimum distance from both the **N-terminus** and **C-terminus** of the mature enzyme to the intact full-length macromolecular substrate (and any N-glycan / cofactor) across `State 1` and `State 2` MD snapshots.
  - **Disqualify C-terminal tags** whenever the C-terminus approaches the substrate/glycan interface (`< 12–15 Å`), threads near the co-substrate exit tunnel, or exhibits low terminal flexibility that could sterically wedge bulky substrates.
- [ ] **Cleavable N-Term `10×His` + `0 mM EDTA` Reverse-IMAC (Default Preferred Architecture):**
  - Place the affinity tag (`10×His` + solubility/spacer linker) on the **cleavable N-terminal pro-cap** upstream of the activation protease site rather than on the mature enzyme.
  - Purify via capture IMAC -> protease cleavage (with **`0 mM EDTA`** in cleavage/dialysis buffer so Ni-NTA resin remains intact and divalent-sensitive metal/cofactor sites are preserved) -> **reverse-IMAC flow-through** to obtain **100% tag-free mature enzyme**.
- [ ] **When a Retained `6×His` Is Tested:** Only retain a terminal `6×His` if both structural distance (`> 15–20 Å` from substrate and tunnels) AND `pI` impact pass audit—and still run a tag-free control when comparing against WT.

---

## 3. Storage/Assay `pH` vs. Theoretical `pI` & Chemical Liability Red-Team
- [ ] **Theoretical `pI` Shift Audit:**
  - Calculate theoretical `pI` of every **mature** variant (with and without any retained tag).
  - Verify `|pI − pH_storage| >= 1.0` and `|pI − pH_assay| >= 0.8–1.0` (avoid introducing basic/acidic surface patches or histidine tags that drag `pI` right into the assay or storage buffer pH, causing precipitation or reversible oligomerization).
  - Keep engineered variants soluble under standard acidic/neutral storage buffers (e.g., mild `pH 6.0–6.5` storage) and buffered reaction conditions.
- [ ] **Deamidation & Chemical Instability Scan:**
  - Scan all designed loops and linkers for **`NG`** (fast Asp/isoAsp deamidation) motifs; replace with **`NA`**, **`QG`**, or structurally neutral equivalents unless crystal/MD hydrogen bonding strictly requires `N`.
  - Check for unpaired surface `Cys`, exposed `Met`/`Trp` hotspots inside engineered pockets, and `DP`/`NP` acid-cleavage motifs under low-pH storage.
- [ ] **Surface Self-Reactivity & Auto-Catalysis Check:**
  - For transferases/ligases/proteases, verify that newly introduced solvent-exposed `Lys`, `Gln`, `Cys`, or scissile loop motifs do **not** sit in sterically accessible conformations on flexible surface loops (`rASA >= 0.40`, high B-factor/`RMSF`) that could trigger enzyme self-cross-linking or auto-proteolysis during high-concentration storage.
  - Verify `apo SAP <= 1.20× WT` to prevent hydrophobic aggregation.

---

## 4. Merit-Only, AA-Only Gene Roster, Tiered Assay Triage & Low-N Post-Mortem
- [ ] **Wet-Lab-Scarce Reliability & `Line 2` Wildcard Cap (`N = 10–20` tubes/round):**
  - Target the `90–100%` per-tube reliability regime via heavy dry-lab filtering (explicitly rejecting `15–50%` volume-gambling).
  - Never pad a gene order to hit an arbitrary split (e.g., never force a `50/50` split between `Line 1` and `Line 2`). Cap de novo / partial-diffusion backbone wildcards (`Line 2`) at **`<= 2–4` slots max** per `10–20` tube round, seeded preferentially via low-noise local partial diffusion (`<= 4–6` aa) around wet-lab-proven hit backbones, and require `Line 2` to beat `Line 1` by a clear risk-adjusted margin across all dry-lab gates.
  - Every ordered construct MUST earn its slot solely via multi-gate merit (`AF3 + SAP + State 1/2/3 2/2 seeds + 50 ns plateau + idecomp=1` + wet-lab hygiene), while preserving controlled mechanistic diversity across non-redundant hypotheses.
  - Always include mandatory in-plate controls: `WT` (positive/negative baseline), `Published Benchmark(s)`, and `Catalytic-Null` (if assay background subtraction is needed).
- [ ] **Pre-Synthesis Fast Tiered Virtual LOO Trim (`< 5 min`, Zero Apo MD):**
  - Before locking synthesis sequences, run **Tier 1** zero-shot narrow-subfamily pLM / MSA log-likelihood + `ThermoMPNN` `ΔΔG` across **every single-mutation leave-one-out (LOO) reversion** of the finalists (`< 5 min` total) to strip out silent expression-killers and zero-gain passenger edits.
  - Run **Tier 2** fast single-reversion AF3 **only** on the few suspicious edits flagged by Tier 1; **never** burn apo MD on `~75` LOO reversions. Use narrow-subfamily pLMs strictly as a **dry-lab fitness/expression veto**, never as a multi-dozen-mutation generator for non-natural substrates.
- [ ] **AA-Only Gene Orders:**
  - Deliver **amino-acid (`AA`) sequences only** in order spreadsheets (`.xlsx`, `.tsv`, `.fasta`): full expression-ready construct AA (including tag + pro-cap + cleavage site + mature domain) AND cleaved mature AA side-by-side with exact length and theoretical `MW`/`pI`.
  - Do **not** generate codon-optimized DNA or restriction-flanked inserts; let the synthesis vendor run host-matched codon optimization directly from verified `AA` sequences.
- [ ] **Zero-Upfront-Tax Tiered Wet-Lab Assay Triage:**
  - **Tier 1 (Upfront on ALL ordered tubes):** Run **only** the single core head-to-head target-activity assay (identical enzyme molarity, substrate stoichiometry, co-substrate excess, buffer, temperature, and quench time across `WT`, `Benchmark`, and variants) plus routine expression/purity verification (`SDS-PAGE`/`A280`). Do **not** burden the bench with upfront active-site titrations or multi-timepoint kinetic curves across every tube.
  - **Tier 2 (Conditional on `2–4` selected tubes ONLY, post-primary readout):** (a) Run **one** early pre-saturation kinetic time point on the top `2–3` hits to separate true `k_cat` below endpoint ceiling, and (b) run a small-substrate / active-site check **only** on `1–2` puzzling "high-expression, zero-activity" duds.
- [ ] **Pre-Registered Low-N (`N < 50`) Post-Mortem:**
  - Before unblinding each round, pre-register a simple **"A vs A+mutation" paired mechanistic falsification checklist** (pooling historical negatives to avoid Berkson selection-bias range restriction).
  - Explicitly **ban** fitting multi-feature ML weights on `N < 50` datasets.

---

## 5. Concise Wet-Lab Handover Package Checklist
Deliver a clean, self-contained bench package (no sprawling prose walls):
1. **AA-Only Order Sheet (`.xlsx`):** Construct ID, design hypothesis, full expression AA, cleaved mature AA, mature length, mature `MW`, mature `pI`, tag/cleavage format, and **deduplicated footnotes** (one footnote per unique caveat/rule, never repeated boilerplate across rows).
2. **Concise Bilingual Bench Handover (EN/ZH):** 1-page expression, `0 mM EDTA` reverse-IMAC purification, cleavage check (`SDS-PAGE` band shift), storage buffer, Tier-1 single core assay SOP, conditional Tier-2 follow-up triggers (`2–4` tubes max), and the pre-registered `"A vs A+mutation"` falsification checklist.
3. **Visual Trajectory & Trace Atlas:** Compact HTML dashboard + PyMOL `.pse` scenes showing `State 1 -> 2 -> 3` conformations, contact/distance traces (`20–50 ns`), and `idecomp=1` release profiles.
4. **MD Control Cross-Validation Proof:** Single summary figure/panel proving Positive/Dead/Benchmark separation, negative-SAR rejection, two-method agreement, `2/2` replicate spread, and explicit classical-MD caveats.
