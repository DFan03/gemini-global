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

## 4. Merit-Only, AA-Only Gene Roster & Fair Head-to-Head Wet-Lab SOP
- [ ] **Merit-Only (`0` Quota-Padding) Selection:**
  - Never pad a gene order to hit an arbitrary split (e.g., forcing equal numbers from `Line 1` and `Line 2` when one line fails gates).
  - Every ordered construct MUST earn its slot solely via multi-gate merit (`AF3 + SAP + State 1/2/3 2/2 seeds + 50 ns plateau + idecomp=1` + wet-lab hygiene), while preserving controlled mechanistic diversity across non-redundant hypotheses.
  - Always include mandatory in-plate controls: `WT` (positive/negative baseline), `Published Benchmark(s)`, and `Catalytic-Null` (if assay background subtraction is needed).
- [ ] **AA-Only Gene Orders:**
  - Deliver **amino-acid (`AA`) sequences only** in order spreadsheets (`.xlsx`, `.tsv`, `.fasta`): full expression-ready construct AA (including tag + pro-cap + cleavage site + mature domain) AND cleaved mature AA side-by-side with exact length and theoretical `MW`/`pI`.
  - Do **not** generate codon-optimized DNA or restriction-flanked inserts; let the synthesis vendor run host-matched codon optimization directly from verified `AA` sequences.
- [ ] **Fair Single-Condition Head-to-Head Assay SOP:**
  - Test `WT`, `Published Benchmark`, and all engineered variants in parallel under **one shared canonical reaction condition** (identical enzyme molarity, substrate stoichiometry, co-substrate excess, buffer, temperature, and time-course quenching) BEFORE any variant-specific optimization, so activity gains cannot be artifacts of pH/temperature/enzyme-loading drift.

---

## 5. Concise Wet-Lab Handover Package Checklist
Deliver a clean, self-contained bench package (no sprawling prose walls):
1. **AA-Only Order Sheet (`.xlsx`):** Construct ID, design hypothesis, full expression AA, cleaved mature AA, mature length, mature `MW`, mature `pI`, tag/cleavage format, and **deduplicated footnotes** (one footnote per unique caveat/rule, never repeated boilerplate across rows).
2. **Concise Bilingual Bench Handover (EN/ZH):** 1-page expression, `0 mM EDTA` reverse-IMAC purification, cleavage check (`SDS-PAGE` band shift), storage buffer, and head-to-head LC-MS/HPLC assay SOP.
3. **Visual Trajectory & Trace Atlas:** Compact HTML dashboard + PyMOL `.pse` scenes showing `State 1 -> 2 -> 3` conformations, contact/distance traces (`20–50 ns`), and `idecomp=1` release profiles.
4. **MD Control Cross-Validation Proof:** Single summary figure/panel proving Positive/Dead/Benchmark separation, negative-SAR rejection, two-method agreement, `2/2` replicate spread, and explicit classical-MD caveats.
