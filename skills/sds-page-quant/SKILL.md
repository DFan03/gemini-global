---
name: sds-page-quant
description: Closed-loop, physics-grounded SDS-PAGE molarity quantification, Coomassie/Stain-Free densitometry, conjugation stoichiometry, and PDF gel image extraction using the portable `sds-quant` CLI. Always use instead of estimating gel band intensities by eye.
---

# SDS-PAGE Quantitative Molarity Skill (`sds-quant`)

Deterministic optical physics + visual QA protocol for **any** LLM/VLM agent (AGY, Claude Code, Codex, Cursor, OpenCode, Gemini/DeepSeek harnesses).

> **Core rule:** NEVER estimate band intensities, concentrations, or molar ratios by eye. Use the deterministic `sds-quant` CLI for all optical math, and use your vision ONLY to verify geometry, lane order, anomalies, and ROI boxes.

## Install

```bash
pip install -e ./sds_quant_toolkit            # core (numpy, scipy, Pillow, matplotlib)
pip install -e "./sds_quant_toolkit[pdf]"     # adds PyMuPDF for PDF decks
```

## 4-Step Closed-Loop Agent Protocol

### Step 1 — Extract & Inspect (with Visual Geometry Check)
- If the input is a **PDF deck**, extract raw original embedded image streams first (never re-rasterize vector arrows onto gels):
  ```bash
  sds-quant extract-pdf --pdf lab_deck.pdf --out ./extracted_gels
  ```
  Inspect `contact_sheet.png` and `manifest.json` (bit-depth, dimensions, `%` clipped).
- Run optical inspection on each gel image:
  ```bash
  sds-quant inspect --image gel.png --lanes 10 --modality auto --out ./inspect_out
  ```
- **Visually open `inspect_overlay.png` at high resolution.** Verify:
  1. Stain polarity (`beer_lambert_od` for bright-bg Coomassie/silver; `linear_fluorescence` for dark-bg Stain-Free/SYPRO; `inverted_fluorescence` for white-bg SYPRO).
  2. Exact lane order left-to-right (check for flipped slides or swapped marker/standard/sample lanes!).
  3. Any bubbles, dust, cracks, or baked-in text labels (record pixel `exclude_y_ranges` from the overlay ruler).
  4. Exact `crop_bbox` `[x0, y0, x1, y1]` if margins/headers/tables remain.

### Step 2 — Compute Sequence Factors (When AA Sequences Are Known)
Run locally (never upload proprietary sequences to external web APIs):
```bash
sds-quant seq-info --fasta constructs.fasta --out ./seq_factors.json
# or single sequence:
sds-quant seq-info --name Ovalbumin --seq "<AA_SEQUENCE>"
```
Outputs exact average MW (kDa), `R/K/H/W/Y/F/C` counts, N-glycan sequons (`N-X-[S/T]`, `X!=P`), Congdon/Tal Coomassie bounds (`rrf_rkh`, `rrf_rk` vs mature BSA = `66.432 kDa`), and Stain-Free TCE `n_trp` molar factor.

Act on warnings:
- `ZERO_TRP`: **STOP** — Stain-Free TCE is physically invalid for `0-Trp` proteins (CLI exits non-zero).
- `N_GLYCAN_SEQUONS`: Report `RRF_RKH` to `RRF_RK` range (glycans suppress Coomassie dye binding and smear bands).
- `LOW_LYSINE` / `LOW_RRF_RKH`: Warn that naive BSA-equivalent mass underestimates load.
- `ACIDIC_PROTEIN` / `IDP_LIKELY`: Expect apparent SDS-PAGE MW upshift.
- `LOW_MW_PEPTIDE` (`<10 kDa`): Warn of fixation loss and nonlinear dye binding.

### Step 3 — Run Deterministic Quantification
Write `gel_spec.json` (see `examples/01_multipoint_coomassie.json`, `02_stain_free_trp.json`, `03_single_point_conjugation.json` and `schemas/gel_spec.schema.json`), then execute:
```bash
sds-quant quantify --config gel_spec.json --out ./quant_out
```
Key override fields in `gel_spec.json` (fix any anomaly in one edit):
- `crop_bbox`: `[x0, y0, x1, y1]` in original pixels
- `flip_lr`: `true` if gel slide was mirrored
- `rotate_deg`: explicit CCW rotation angle (deg)
- `exclude_y_ranges`: `[[y0, y1], ...]` to exclude bubbles or baked-in text
- `lane_centers_x`: `{"S1": 120, ...}` or `lane_bounds_x`: `[[x0, x1], ...]`
- `band_windows`: `{"U1": [y_top, y_bot]}` (multi-point) or `{"2": {"Protein_A": [y_top, y_bot]}}` (single-point)

For conjugation/reaction gels (`mode: "single_point"`), `results.json` returns `pmol_naive`, `pmol_rkh`, `pmol_rk`, `molarity_uM_rkh`, `molarity_uM_rk`, `rg_discrepancy_pct`, `clipped_pixels`, `saturated`, and per-lane `molar_ratio_b_to_a_rkh` / `limiting_yield_pct_rkh`.

### Step 4 — Mandatory Visual Overlay QA Loop
**Visually open `quant_overlay.png` at high resolution BEFORE reporting any number.** Check:
- **Panel A (ROIs):** Every standard/unknown box cleanly frames its target band (not adjacent smears, ladder bands, bubbles, or text).
- **Panel B (Profiles/Doublet Fits):** Observed 1D profile matches fitted curve; baseline sits cleanly on background; doublet peaks resolve correctly.
- **Panel C (Calibration Curve / IOD Map):** Curve is physically sensible, `LOOCV` error is low, and no `SAT` flag is overlooked.

If **ANY** box drifts, clips text/bubbles, mis-indexes a lane, or swaps a doublet peak: edit `gel_spec.json`, re-run Step 3, and re-inspect `quant_overlay.png` until clean.

## Strict Anti-Patterns (Never Do These)
1. **No eyeball quantification** — never guess `uM`, `ng`, or molar ratios from raw pixels or visual darkness alone.
2. **No raw grayscale on RGB Coomassie** — Coomassie absorbs maximally near `593-595 nm` (Red channel); averaging RGB mixes weakly absorbing Blue light and induces Beer-Lambert nonlinearity.
3. **No sRGB gamma inversion on 16-bit linear TIFFs** — scientific gel scanners output linear 16-bit intensities; `sds-quant` refuses gamma inversion on 16-bit images by default.
4. **No ignoring saturation flags** — if `saturated: true` (8-bit `<=2`/`>=253` or black-level plateau; 16-bit `>90%` full-well; or `>0.75 * Vmax` hyperbolic), report `molarity_uM` strictly as a **lower bound** alongside `clipped_pixels`.
5. **No Beer-Lambert OD on fluorescence** — Stain-Free TCE and SYPRO Ruby obey linear fluorescence (`I - I_bg`), not `-log10(I / I_bg)`, and Stain-Free TCE scales with `moles * N_Trp`, not protein mass.
6. **No external API uploads of proprietary sequences** — run `sds-quant seq-info` strictly locally.
