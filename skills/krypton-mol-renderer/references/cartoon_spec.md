# Krypton PyMOL-Style Cartoon Rendering Specification

Reference specification for `KryptonCartoonViewer` (`tools/krypton_cartoon_engine.js`) and `extract_cartoon_json.py` (`tools/extract_cartoon_json.py`).

## 1. Input Data Compatibility
Supports both Stage-1 and Stage-2 structure records:
- **Stage 2:** `ca_a` `[x, y, z, resnum, dom]` (or `[x, y, z, resnum, resname, dom, ss]`), `ca_b` `[x, y, z, resnum, ss]`, `glycan_atoms` `[x, y, z, elem, res_idx, (ccd)]`, `glycan_bonds` `[[i, j]]`, `glycan_link`, optional `glycan_rings`, `hbonds` (`[..., "gly"|"s4"]`), `clashes` (`[x1,y1,z1,x2,y2,z2,dist]`), `meta`.

## 2. Catmull-Rom Spline Interpolation
- Contiguous chain segments split when `Cα–Cα > 5.0 Å` or `|Δresnum| > 2` (or domain filter excludes a residue).
- Centripetal/uniform Catmull-Rom interpolation with `subdiv = 5` sub-steps per residue interval and endpoint duplication (`P_{-1} = P_0`, `P_n = P_{n-1}`).
- Adjacent SS runs share boundary midpoints/junction Cα points so helices, strands, and loops join with zero visual gaps.

## 3. Secondary Structure Geometry & Two-Tone Shading
- **α-Helices (`H`):**
  - Wide helical ribbon (`width = 2.1 Å`, `halfW = 1.05 Å`).
  - Smooth local helix axis vector `A_i = normalize(P_{i+2} - P_{i-2})` and outward radial normal `N_i = normalize(P_i - 0.5*(P_{i-1} + P_{i+1}))` orthogonalized against spline tangent `T(t)` (`B(t) = normalize(T(t) × N(t))` aligned along the helix axis).
  - Two-tone PyMOL shading: outer faces (`N_cam.z >= 0`) use saturated chain/domain hue with Lambertian (`max(0, N·L)`) + Blinn-Phong specular (`(N·H)^24`) lighting; inner faces (`N_cam.z < 0`) use a darker warm-grey/desaturated tint (`cartoon_highlight_color` style). Subtle `0.55px` edge strokes.
- **β-Sheets (`S` / `E`):**
  - Pleated flat ribbon (`width = 1.9 Å`, `halfW = 0.95 Å`) with gently smoothed Cα centerline (`0.22` Laplacian smoothing inside strand interior) and parallel-transported strand normal modulated by alternating Cα pleat direction.
  - **N→C Directional Arrowhead:** Over the final `~1.3` residues (`~3.3 Å`, `headSteps = round(subdiv * 1.3)`), width flares from `1.0×` to `1.55×` at the barb base and tapers linearly to `0.15 Å` (`halfW = 0.075 Å`) at the C-terminal tip. Crisp `0.55px` edge outlines.
- **Loops (`L`):**
  - Smooth rounded shaded cylinders (`radius = 0.42 Å`) with subtle outline and axial highlight along the spline.

## 4. Cα-Distance Secondary Structure Inference (`ca_a` & Fallback)
When residues carry domain tags (`S4`, `CTLD`, `LINK`, `NECK`, `OTHER`) without `"H"/"S"/"L"`:
1. Compute `d13 = d(Cα_{i-1}, Cα_{i+1})`, `d14` window `{d(i-3,i), d(i-2,i+1), d(i-1,i+2), d(i,i+3)}`, and bend angle `θ = ∠(Cα_{i-1}, Cα_i, Cα_{i+1})`.
2. **Helix (`H`):** `4.7 <= d13 <= 6.0 Å`, `min(d14) <= 6.0 Å`, `mean(d14) <= 6.4 Å`, and `75° <= θ <= 108°` (break-guarded at `Cα–Cα <= 4.8 Å`).
3. **Strand (`S`):** Not `H`, `d13 >= 6.15 Å`, `θ >= 106°`, and `max(d14) >= 8.2 Å` (when 4-residue window exists).
4. **Smoothing:** Bridge 1-residue `"L"` gaps flanked by identical `"H"` or `"S"`, then demote any `"H"` or `"S"` run shorter than `3` residues to `"L"`.

## 5. SNFG Pyranose Ring Shading
- Detect 6-membered rings from `glycan_bonds` via bounded DFS 6-cycle search, ordered cyclically around the ring.
- CCD / topological color palette:
  - `NAG` (GlcNAc): `#2e6fd9`
  - `MAN` / `BMA` (Mannose): `#2aa85b`
  - `FUC` (Fucose, 6-deoxy): `#e03e3e`
  - `GAL` (Galactose): `#f0b429`
  - `SIA` / `NEU`: `#a855f7`
  - Fallback hexose: `#d97706`
- Rendered as translucent shaded 6-gon polygons (`alpha ~0.58` modulated by `|N_cam.z|`) sorted in full Painter's depth order alongside stick bonds and O/N spheres.

## 6. Numerical Safety
- All vector normalizations (`safeNorm`) guard `||v|| < 1e-5` with deterministic orthonormal fallbacks so `NaN` never enters projected coordinates or canvas draw calls.
