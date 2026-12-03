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

## Active Resumed Jobs (Post-Reboot `2026-12-03 10:44 CST` / `02:44 UTC`)
All 4 MDs resumed cleanly from their `2.5000 ns` checkpoints (`step 833333`) with `CUDA` platform active and `nvidia-smi` reporting healthy GPU utilization (`44–98%`):

- **GPU 0 (`#20 MG3H3c_S1b`):** `md_h3s1_mg3h3c_s1b_hbnet5h_n624_a3g3f_50ns` — **PID `2214`** (resumed `2.5000 -> 2.5501 ns`, `121.96 ns/day` ramping, `45%` util, `736 MiB`, `265.8 W`)
  - Out dir: `/data/dongli/protein-design/glyco_binders/runs/mini_gal3_div_75_120/s1_h3_elbow_colab/md_out/md_h3s1_mg3h3c_s1b_hbnet5h_n624_a3g3f_50ns/pos_n624_a3g3f/`
- **GPU 1 (`#22 MG3H3c_S1c`):** `md_h3s1_mg3h3c_s1c_mcmc6h_n624_a3g3f_50ns` — **PID `2211`** (resumed `2.5000 -> 2.5501 ns`, `115.64 ns/day` ramping, `50–98%` util, `776 MiB`, `293.1 W`)
  - Out dir: `/data/dongli/protein-design/glyco_binders/runs/mini_gal3_div_75_120/s1_h3_elbow_colab/md_out/md_h3s1_mg3h3c_s1c_mcmc6h_n624_a3g3f_50ns/pos_n624_a3g3f/`
- **GPU 2 (`#6 MG3_S2b`):** `md_fht_s2_cp_bb11_sol02_cctri4h_n624_a3g3f_50ns` — **PID `2212`** (resumed `2.5000 -> 2.5501 ns`, `117.55 ns/day` ramping, `92–97%` util, `776 MiB`, `268.2 W`)
  - Out dir: `/data/dongli/protein-design/glyco_binders/runs/fixed_head_trimer_rfd4/md_out/md_fht_s2_cp_bb11_sol02_cctri4h_n624_a3g3f_50ns/pos_n624_a3g3f/`
- **GPU 3 (`#2 Gal3WT_Rib`):** `md_arm2_wt_gal3c_s1_rib_bb07_sol02_hbnet5h_n624_a3g3f_50ns` — **PID `2213`** (resumed `2.5000 -> 2.5501 ns`, `105.25 ns/day` ramping, `63–89%` util, `772 MiB`, `279.2 W`)
  - Out dir: `/data/dongli/protein-design/glyco_binders/runs/wt_gal3c_trimer_s1/md_out/md_arm2_wt_gal3c_s1_rib_bb07_sol02_hbnet5h_n624_a3g3f_50ns/pos_n624_a3g3f/`
- **Note:** `#4 md_fht_s2_cp_bb02_sol02_hbnet5h_n624_a3g3f_100ns_ext` is NOT chained in a raw shell wrapper on GPU 0; `gpu_cluster_scheduler.py` manages subsequent queue dispatch.

## Driver / NVML Status (Resolved `2026-12-03 10:44 CST`)
- **Active Driver / CUDA:** NVIDIA Driver `580.178.04`, CUDA `13.0`, NVML healthy (`0` mismatch).
- **Package Hold Applied:** All 20 `nvidia*` / `libnvidia*` packages locked via `sudo apt-mark hold` (`apt-mark showhold` verified), preventing future `unattended-upgrade` NVML mismatches.
- **Sudo Check:** `dongli` has passwordless `sudo` (`sudo -n true` -> `YES`).

## Scheduler Integration (`linuxbox`)
- **Service:** `gpu-cluster-scheduler.service` on `linuxbox` (`glyco_binders/scripts/gpu_cluster_scheduler.py`, queue `glyco_binders/runs/wave15_multivalent_s4lock/cluster_queue/`)
- **State / Logs:** `glyco_binders/logs/cluster_status.json` and `glyco_binders/logs/cluster_events.jsonl`
- **Current Node Status:** `HOST_NVML_RECOVERED` logged (`nvml_error=false`, `reachable=true`). The 4 resumed MD job JSONs were moved from `cluster_queue/failed/` back to `cluster_queue/running/` with updated `remote_pid`s (`2214, 2211, 2212, 2213`).
