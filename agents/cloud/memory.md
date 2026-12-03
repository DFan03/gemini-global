# Cloud Compute Server (`cloud`) — Verified Memory

## Access & Hardware
- **Host / SSH Path:** `cloud` (accessed via `ssh work "ssh cloud ..."`)
- **Hostname:** `sa7uyi6w.vm`
- **User:** `dongli`
- **GPUs:** `4× RTX 4090` (`24 GB` VRAM each, GPUs 0–3)

## Storage, Environments & Directory Layout
- **Disk:** `/data` (~`181 GiB` free at launch)
- **OpenMM Environment:** OpenMM `8.6.1` CUDA at `/data/miniforge3/envs/openmm/bin/python`
- **Tools & Weights:** Synced under `/data/tools/` and `/data/weights/`
- **MD Wrapper Logs:** `/data/dongli/protein-design/md_runs/logs/`
- **MD Outputs:** `/data/dongli/protein-design/glyco_binders/runs/.../md_out/` (`pos_n624_a3g3f_state.csv` and `pos_n624_a3g3f_metrics_live.json`)

## Active Jobs & GPU Allocation (`2026-12-03 11:09 CST` / `03:09 UTC`)
- **GPU 0 (RUNNING):** `#20 MG3H3c_S1b` (`md_h3s1_mg3h3c_s1b_hbnet5h_n624_a3g3f_50ns`) — **PID `2214`**, `736 MiB`, `91%` util (`285 W`), running cleanly.
  - Out dir: `/data/dongli/protein-design/glyco_binders/runs/mini_gal3_div_75_120/s1_h3_elbow_colab/md_out/md_h3s1_mg3h3c_s1b_hbnet5h_n624_a3g3f_50ns/pos_n624_a3g3f/`
- **GPU 1 (FREE — Pending Bare-Binder MD):** Previously `#22 MG3H3c_S1c` (PID `2211`, cancelled per PI `2026-12-03 11:08 CST`, moved to `cluster_queue/cancelled/`). Now `1 MiB`, `0%` util — queued next for bare-binder MD (`099_E55Q_R27Q` once `coder` confirms the bare-protein OpenMM command).
- **GPU 2 (FREE — RESERVED FOR PI TESTING):** Previously `#6/#16 MG3_S2b` (`md_fht_s2_cp_bb11_sol02_cctri4h_n624_a3g3f_50ns`, PID `2212`, cancelled per PI `2026-12-03 11:08 CST`, moved to `cluster_queue/cancelled/`). Verified **100% FREE** (`1 MiB`, `0%` util, `P5`). **DO NOT dispatch automated jobs to GPU 2 without PI clearance.**
- **GPU 3 (RUNNING):** `#2 Gal3WT_Rib` (`md_arm2_wt_gal3c_s1_rib_bb07_sol02_hbnet5h_n624_a3g3f_50ns`) — **PID `2213`**, `772 MiB`, `46%` util (`294 W`), running cleanly.
  - Out dir: `/data/dongli/protein-design/glyco_binders/runs/wt_gal3c_trimer_s1/md_out/md_arm2_wt_gal3c_s1_rib_bb07_sol02_hbnet5h_n624_a3g3f_50ns/pos_n624_a3g3f/`
- **Note:** `#4 md_fht_s2_cp_bb02_sol02_hbnet5h_n624_a3g3f_100ns_ext` is NOT chained in a raw shell wrapper on GPU 0; `gpu_cluster_scheduler.py` manages subsequent queue dispatch.

## Driver / NVML Status (Resolved `2026-12-03 10:44 CST`)
- **Active Driver / CUDA:** NVIDIA Driver `580.178.04`, CUDA `13.0`, NVML healthy (`0` mismatch).
- **Package Hold Applied:** All 20 `nvidia*` / `libnvidia*` packages locked via `sudo apt-mark hold` (`apt-mark showhold` verified), preventing future `unattended-upgrade` NVML mismatches.
- **Sudo Check:** `dongli` has passwordless `sudo` (`sudo -n true` -> `YES`).

## Scheduler Integration (`linuxbox`)
- **Service:** `gpu-cluster-scheduler.service` on `linuxbox` (`glyco_binders/scripts/gpu_cluster_scheduler.py`, queue `glyco_binders/runs/wave15_multivalent_s4lock/cluster_queue/`)
- **State / Logs:** `glyco_binders/logs/cluster_status.json` and `glyco_binders/logs/cluster_events.jsonl`
- **Current Node Status:** `HOST_NVML_RECOVERED` logged (`nvml_error=false`, `reachable=true`). `#20` (`PID 2214`) and `#2` (`PID 2213`) remain tracked in `cluster_queue/running/`; cancelled `#22` and `#6/#16` were moved to `cluster_queue/cancelled/` (`failed: 0`).
