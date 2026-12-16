---
name: krypton-mol-renderer
description: Build self-contained PyMOL-style cartoon HTML5 <canvas> 3D molecular viewers (KryptonCartoonViewer), PDB/mmCIF secondary-structure & SNFG glycan geometry extractors, and headless PyMOL structural renderers.
---

# Krypton Molecular Renderer Skill

## Procedure
1. Read `~/.gemini/skills/krypton-mol-renderer/references/agent_guide.md` and `~/.gemini/skills/krypton-mol-renderer/references/cartoon_spec.md`.
2. Inspect input structure JSON/JS or PDB/mmCIF schemas (`ca_a`, `ca_b`, `glycan_atoms`, `glycan_bonds`, `glycan_link`, `glycan_rings`, `if_sticks`, `n624`, `hbonds`, `clashes`) and preserve full backward compatibility with `KryptonCartoonViewer` / `ProteinViewer3D` (`load()`, `loadStruct()`, `resizeAndRender()`, `setFocus()`, `toggle()`, `reset()`, mouse/wheel drag/zoom).
3. When extracting coordinates from PDB/mmCIF, use `~/.gemini/skills/krypton-mol-renderer/tools/extract_cartoon_json.py` (strictly stdlib, real atomic coordinates, backbone H-bond / Cα-distance SS inference, and 6-membered pyranose ring detection).
4. When embedding or updating the 3D `<canvas>` engine, use `~/.gemini/skills/krypton-mol-renderer/tools/krypton_cartoon_engine.js` with zero external CDNs, true PyMOL-style cartoon ribbons/arrowheads/loops, SNFG pyranose ring shading, full Painter's depth sorting, and degenerate-vector `NaN` guards.
5. Run mandatory verification before returning `DONE`:
   - `node --check ~/.gemini/skills/krypton-mol-renderer/tools/krypton_cartoon_engine.js`
   - Headless Node mock-canvas simulation verifying `"cartoon"` and `"tube"` modes emit `> 0` filled ribbon quads/polygons + arrowhead triangles + SNFG sugar rings and `0` `NaN` coordinates.
   - `python3 -m pytest -q tests/test_krypton_cartoon.py` (when extractor or tests are modified).

## Standard Explicit-Solvent MD Movie Rendering (`build_clean_md_movie_pse.py`)
Every explicit-solvent MD trajectory `.pse` movie MUST follow this verified standard (`glyco_binders/scripts/build_clean_md_movie_pse.py`, tested by `tests/test_build_clean_md_movie_pse.py`):
1. **Compute Location:** Always execute on `work` (`ssh work`); NEVER run trajectory unwrapping, alignment, or PyMOL movie rendering on `linuxbox` or `Mac`.
2. **PBC Unwrapping & Co-Localization:** Always use covalent-bond-BFS PBC unwrapping (`unwrap_complex_frame`) followed by 27-image whole-complex co-localization onto the reference component. NEVER use naive atom-0 wrapping, which splits elongated multimers across periodic box boundaries.
3. **Bond Integrity Assertion:** Programmatically assert `max_covalent_bond_A < 2.5` (`compute_max_covalent_bond_A`) across ALL frames both after alignment and after PyMOL `.pse` reload before delivering the `.pse`.
4. **PyMOL Alignment, Secondary Structure & Styling:**
   - Align all frames via `cmd.intra_fit` on binder+target CA atoms (`chain B+C+D and name CA`, fallback `polymer.protein and name CA`).
   - Call `cmd.dss()` on the multi-state object so helices and sheets render as proper cartoons rather than skinny loop wires.
   - Hide all raw lines (`cmd.hide("everything", "all")`; assert `rep_lines == 0` on reload).
   - Render on `bg_color white` with `movie_fps=15`: Sushi 4 / target (`chain A`) as `gray70` cartoon, binder subunits (`chain B/C/D`) as distinct colored cartoons (`tv_blue`, `aquamarine`, `palegreen`), glycan as sticks (`stick_radius=0.22`, stem `gray85`) with terminal Gal (`resn GAL+GLA+0LB+4LB or chain N+O+P`) in bright `yellow`, and pocket Trp (`within 6.5` of Gal) as `orange` sticks.
5. **Exact CLI Invocation (on `work`):**
   ```bash
   python3 glyco_binders/scripts/build_clean_md_movie_pse.py \
     --traj-pdb <raw_traj.pdb[.gz]> \
     --box-meta-json <box_meta.json> \
     --out-aligned-pdb <aligned_clean.pdb> \
     --out-aligned-pdb-gz <aligned_clean.pdb.gz> \
     --out-pse <clean_md_movie.pse> \
     --obj-name <obj_name> \
     --stride 10 \
     --fps 15 \
     --preview-png <preview.png> \
     --report-json <movie_report.json>
   ```
