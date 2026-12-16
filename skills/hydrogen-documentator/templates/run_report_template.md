# <Target / Campaign Name> — Technical Run & Funnel Report

**Status (<YYYY-MM-DD> UTC): <CONCLUDED / DRY-RUN PASSED / IN PROGRESS>.** <One-sentence bold takeaway stating generator, sequence engine, total backbones/complexes evaluated, number of final intact-buried winners, and lead candidate ID with headline metrics.>

---

## 1. Pipeline Funnel Summary

*Source TSVs: [`filter.tsv`](file:///ABSOLUTE/PATH/TO/filter.tsv), [`master.tsv`](file:///ABSOLUTE/PATH/TO/master.tsv).*

| Stage | Gate Definition & Thresholds | Input (`N`) | Passed (`N`) | Yield (`%` of Stage) | Cumulative Yield (`%`) |
|---|---|---:|---:|---:|---:|
| **1–2. Backbone Generation** | RFD4-Proteina on `<target_context>` (`<len_range> aa`, hotspots `<residues>`) | — | `<N_bb>` | 100.0% | 100.0% |
| **3. Structural & Intact Filter** | Geometry OK + `n_c45 >= 1` + `<site>_buried_frac >= 0.75` + `intact_clash_ok == 1` | `<N_bb>` | `<N_surv>` | `<pct>%` | `<pct>%` |
| **4. Sequence Design & AF3** | SolubleMPNN / standard ProteinMPNN (`0 Cys`, `0 Pro`, `Ala <= 25%`, `0 N-X-S/T`) + clean single-domain AF3 | `<N_surv>` BBs | `<N_af3>` seqs | — | 100.0% (seq base) |
| **5. Relax & Buried-Intact Gate** | `tmol FastRelax` + `fold_proxies_ok == 1` + `bind_pass == 1` (`buried >= 0.75`) + `intact_clash_ok == 1` | `<N_af3>` | `<N_buried>` | `<pct>%` | `<pct>%` |
| **6. Monomer & Multi-Domain Gate** | Monomer AF3 (`mono_fold_ok == 1`), multi-domain competition (`stays_on_site == 1`), ReGlyco steric block | `<N_buried>` | `<N_final>` | `<pct>%` | **`<pct>%`** |

---

## 2. Stage Wall Times (UTC)

*Source TSV: [`timings.tsv`](file:///ABSOLUTE/PATH/TO/timings.tsv) on `work` (`/data/dongli/pd/runs/<run_dir>/`).*

| Stage | Start (UTC) | End (UTC) | Wall Time (s) | Wall Time (h:m:s) | Compute / Concurrency Notes |
|---|---|---|---:|---:|---|
| `stage1_prep` | `<YYYY-MM-DDTHH:MM:SSZ>` | `<YYYY-MM-DDTHH:MM:SSZ>` | `<sec>` | `<hh:mm:ss>` | CPU prep + MSA crop check |
| `stage2_gen` | `<YYYY-MM-DDTHH:MM:SSZ>` | `<YYYY-MM-DDTHH:MM:SSZ>` | `<sec>` | `<hh:mm:ss>` | `<N>` shards, `taskset` NUMA 0 |
| `stage3_filter` | `<YYYY-MM-DDTHH:MM:SSZ>` | `<YYYY-MM-DDTHH:MM:SSZ>` | `<sec>` | `<hh:mm:ss>` | Parallel intact-clash screen |
| `stage4_mpnn_af3` | `<YYYY-MM-DDTHH:MM:SSZ>` | `<YYYY-MM-DDTHH:MM:SSZ>` | `<sec>` | `<hh:mm:ss>` | `flock -s` GPU workers |
| `stage5_score_relax` | `<YYYY-MM-DDTHH:MM:SSZ>` | `<YYYY-MM-DDTHH:MM:SSZ>` | `<sec>` | `<hh:mm:ss>` | `tmol FastRelax` + SASA |
| `stage6_mono_comp` | `<YYYY-MM-DDTHH:MM:SSZ>` | `<YYYY-MM-DDTHH:MM:SSZ>` | `<sec>` | `<hh:mm:ss>` | Monomer AF3 + competition + `.pse` |

---

## 3. Ranked Final Winners (Verified `0 Cys` · MPNN `0 Pro` · Separate `RFD4-*` Track)

*Note: Pre-MPNN `0-Cys` RFD4 candidates (if any) are explicitly prefixed `RFD4-*` with Pro/sequon counts shown. Matched interface-scrambled negative controls carry `-ctl` suffixes.*

| Delivery Code | Design ID | Sequence Engine | Len (aa) | Cys / Pro / Seq | Single-Dom ipTM | ipSAE | RMSD (Å) | Buried (`%`) | `E_site` | Multi-Dom ipTM | Whole-Enz Clash<3Å | ReGlyco Blocked |
|---|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **`<BBXX-A>`** | `<design_id>` | SolubleMPNN | `<len>` | `0C / 0P / 0seq` | `<iptm>` | `<ipsae>` | `<rmsd>` | `<pct>%` | `<E>` | `<m_iptm>` | `<clashes>` | `<k/n>` |

---

## 4. Negative / Ablation Findings & Caveats

- **Rejected / Null Branches:** <Summarize main failure mode quantitatively from `filter.tsv` / `master.tsv` rather than omitting negative results.>
- **Limitations:** Stage-1 predictions evaluate unglycosylated target conformations and computational steric blocking; experimental binding and per-batch occupancy sensitivity require wet-lab validation against `-ctl` negative controls.

---

## 5. Deliverable Links

- **Master Metrics TSV:** [`master.tsv`](file:///ABSOLUTE/PATH/TO/master.tsv)
- **Stage Timings TSV:** [`timings.tsv`](file:///ABSOLUTE/PATH/TO/timings.tsv)
- **Winner 3D PyMOL Sessions (`.pse` only for final winners):** [`passers_pse/`](file:///ABSOLUTE/PATH/TO/passers_pse)
- **Wet-Lab Handover Package (if built):** [`ready_to_test/<batch>/`](file:///ABSOLUTE/PATH/TO/ready_to_test)
