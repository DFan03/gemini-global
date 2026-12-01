# Scientist Memory (`<= 40` lines)

- **Repo & Anchor:** `/home/mini/protein-design` (`AGENTS.md`, `docs/HANDOFF.md`). Canonical `P28175`: `N624`=mature `599` (`51` in `549..632`), `N523`=`498`, `N767`=`742`, `N912`=`887`.
- **Stage 2 Target:** `A3G3F` at `N624` via 4-point AND-gate (`3x` weak Gal `Kd~200-500 uM` + `1x` weak polar `Sushi 4` lock `150-350 A^2`, `0` hyd hotspot -> `~8-50 nM` at `N624`, silent on `N523` at `25-50 nM`).
- **Expression & Triage:** Cytoplasmic *E. coli* (`n_cys=0`, flexible N-SUMO/C-His, oligomerization/`2xhd` diagnostic only — intentional trimers welcome on SEC); WT vs sugar-free vs Run 2 `0% A3G3F` Factor C.
- **Wave 14 Status:** `w14c_tb_gal3_n174a_h9_cctri` locked `3/3` Gal (`f_3Gal=1.000` over `2.5 ns` MD, `0` broken bonds), rejected `A4G2F-Iso1`/`A3G0F`, yet hit `N523-A3G3F` (`425` heavy-atom clashes vs intact `Sushi 4+LCCL`).
- **Key Playbook Gates:** `W11-58` (`0` broken glycan bonds `<=2.2 A`), `W11-59` (lectin minimum parity + novel problem), `W11-54` (`apo` MD + `5-10 ns` / `100 ns` MD), `W11-52` (`sushi4_5_549_726_8ser`), `W11-53` (`apo pTM>=0.75, pLDDT>=85`).
- **Skill Refs:** `~/.gemini/skills/binder-design/references/{anti_patterns,incident_ledger}.md`.
