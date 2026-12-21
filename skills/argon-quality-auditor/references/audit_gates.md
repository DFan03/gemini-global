# Argon Complete Domain, Code & Statistical Audit Gates (privacy gate retired 2026-11-30)

Every deliverable from **Neon (`Ne`)**, **Hydrogen (`H`)**, or **Helium (`He`)** must clear all applicable gates below before Main accepts delivery.

## Gate 1 — Biological & Protein-Design Constraints
1. **`0 Cys` Universal Rule (`CYS_VIOLATION`):** Every designed binder and `-ctl` negative control sequence MUST have `0` Cysteine residues (`C == 0`), with zero exceptions across both MPNN and pre-MPNN `RFD4-*` cohorts.
2. **`0 Pro` MPNN Rule (`PRO_VIOLATION`):** Every MPNN / SolubleMPNN / BoltzGen sequence MUST have `0` Proline residues (`P == 0`). Unmodified `0-Cys` pre-MPNN RFD4 structures evaluated via direct AF3 may retain native Prolines ONLY when explicitly prefixed `RFD4-*` or `rfd4raw_*` and labeled separately in prose/tables.
3. **Glycan Sequon Rule (`SEQUON_VIOLATION`):** Modern SolubleMPNN cohorts (`v2`–`v4+`) forbid `N-X-S/T` (`X != P`) sequons (`--forbid-sequon`), with `--exempt-rfd4-sequon` allowed solely for explicitly tagged `RFD4-*` rows (or legacy `BB01-A` historical carryover when documented).
4. **Target Burial & Whole-Enzyme Triage:**
   - Target Asn sidechain burial `SASA >= 75%` (`<site>_buried_frac >= 0.75`) verified both pre-relax and post-relax (no unburied `gate2` decoy bypass).
   - Intact multi-model steric screen (`intact_clash_ok == 1`), single-domain clean refold + multi-domain competition check (`arm2_stays_on_<site> == 1`), monomer self-fold sanity (`mono_fold_ok == 1`), and ReGlyco steric blocking verified.
5. **Matched Negative Controls & `.pse` Discipline:**
   - Every wet-lab candidate in `ready_to_test/` is paired 1:1 with a fold-verified, interface-scrambled `-ctl` negative control.
   - PyMOL `.pse` 3D sessions are generated strictly for final passing winners (never bulk-rendered for failed candidates).

## Gate 2 — Offline HTML & Standing Safety Rules
1. **Zero External CDN / Telemetry (`HTML_EXTERNAL_CDN`):** HTML deliverables (`docs/*.html`) must be 100% self-contained (`0` `http://`, `https://`, or `//` URLs in `src`, `href`, `xlink:href`, `srcset`, or CSS `@import`/`url()`), with valid `<!DOCTYPE html>` and balanced tags (`HTML_UNBALANCED_TAG`).
2. **Privacy Audit (`--check-privacy` checks — formerly Server Anonymity / `SERVER_TMP_MISUSE` / `PRIVACY_MS_LEAK`):** **SKIPPED across all tasks per user decision 2026-11-25** (`"you may, from now on, skip the privicy check for all tasks."`). Continue keeping secrets/weights out of git and keeping HTML/TSV/metric/`pytest` verification active.

## Gate 3 — Quantitative Claim, Citation & Terminology Reconciliation
1. **Cell-by-Cell TSV Grounding (`.claude/agents/claim-auditor.md`):** Recompute funnel counts, percentages (`passed / input * 100`), medians/ranges, and individual winner rows directly from raw TSVs (`filter_*.tsv`, `master_*.tsv`, `picks.tsv`, `metrics.tsv`, `timings.tsv`). Any discrepancy beyond stated rounding precision is `NEEDS_FIX`.
2. **Citation Integrity (`.claude/agents/citation-checker.md`):** Every literature claim or tool default cites a verified entry in `reference/literature/`, `docs/tool_dossiers/<tool>.md` (`file:line` + commit SHA), or local full-text digest.
3. **Terminology & Budget Hygiene:**
   - Prose uses **"standard ProteinMPNN"** rather than ambiguous "vanilla".
   - `docs/HANDOFF.md` stays `<= 80` lines with `UTC` timestamps and dated user decisions.
   - File links use clickable `[basename](file:///absolute/path)` format and resolve on disk.

## Gate 4 — Code & Statistical Hygiene (`~/.gemini/skills/argon-quality-auditor/references/stat_check.md`)
1. **Unit Tests & Control Symmetry:** `python3 -m pytest -q` passes with `0` failures, including `pytest tests/test_control_symmetry.py` confirming frozen positive controls pass every active hard gate.
2. **Single-Source-of-Truth Gate Authority:** All active thresholds originate from `config/gates_<ver>_locked.yaml`; output JSONs stamp `gates_version` + `gates_sha256` + clean-git check (zero dirty-tree production runs); auto-generated doc gate tables pass `render_gates_doc.py --check`.
3. **Independent Units vs Pseudoreplication:** Funnel and benchmark comparisons distinguish independent parent backbones (`n` scaffolds) from sibling sequences (`N` MPNN samples per scaffold) and report negative/null cohorts alongside winners.
4. **Idempotence & Determinism:** Pipeline scripts seed RNGs (`--seed`), preserve input immutability, guard stages with `.done_<stage>`, fail closed (no `except: pass`, no raw-CIF fallback when FastRelax outputs are missing), and log UTC progress to `$RUN/timings.tsv`.
