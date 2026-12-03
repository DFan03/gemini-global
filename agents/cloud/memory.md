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

## Active Jobs & GPU Allocation (`2026-12-03 11:23 CST` / `03:23 UTC`)
- **GPU 0 (RUNNING):** `#20 MG3H3c_S1b` (`md_h3s1_mg3h3c_s1b_hbnet5h_n624_a3g3f_50ns`) — **PID `2214`**, `6.95 ns / 50 ns` (`172.46 ns/day`), `85–91%` util, `736 MiB`, `302 W`.
  - Out dir: `/data/dongli/protein-design/glyco_binders/runs/mini_gal3_div_75_120/s1_h3_elbow_colab/md_out/md_h3s1_mg3h3c_s1b_hbnet5h_n624_a3g3f_50ns/pos_n624_a3g3f/`
- **GPU 1 (RUNNING — Migrated from `work:0`):** `#18 MG3Db_S1a_SMP2_MCMC6h` (`md_h3s1_mg3db_s1a_mcmc6h_n624_a3g3f_50ns`) — **PID `26958`**, `13.30 ns / 50 ns` (`140.27 ns/day`), `91%` util, `810 MiB`, `309 W`. Migrated by `gpu_cluster_scheduler.py` off contested `work:0` at `11:12 CST` (~6.3 h remaining). Recovered into `cluster_queue/running/`.
  - **Hold on `099_E55Q_R27Q`:** Did NOT overwrite GPU 1 because `PID 26958` is actively running; `bare_s4s5_099_e55q_r27q_50ns` is staged and queued at top priority (`priority_score: 610`) in `cluster_queue/pending/`.
- **GPU 2 (RESERVED FOR PI TESTING):** Locked in `reserved_gpus.json` (`reason: reserved:PI manual testing`). Currently running PI's manual `rfd4` test (`PID 36552`, `2398 MiB`). **DO NOT dispatch automated jobs or touch GPU 2.**
- **GPU 3 (RUNNING):** `#2 Gal3WT_Rib` (`md_arm2_wt_gal3c_s1_rib_bb07_sol02_hbnet5h_n624_a3g3f_50ns`) — **PID `2213`**, `6.30 ns / 50 ns` (`148.45 ns/day`), `75%` util, `772 MiB`, `277 W`.
  - Out dir: `/data/dongli/protein-design/glyco_binders/runs/wt_gal3c_trimer_s1/md_out/md_arm2_wt_gal3c_s1_rib_bb07_sol02_hbnet5h_n624_a3g3f_50ns/pos_n624_a3g3f/`

## Staged Bare-Protein MD Queue (`2026-12-03 11:23 CST`)
- **Inputs staged on both `linuxbox` & `cloud` (`/data/dongli/protein-design/glyco_binders/runs/bare_s4s5_md/inputs/`):** `10` bare-binder CIFs (`099_E55Q_R27Q`, `BB25-A`, `BB23-A`, `BB27-A`, `BB01-A`, `BB02-A`, `BB26-A`, `052_K64A_S35G`, `BB28-A`, `BB24-A`).
- **Pending Queue (`cluster_queue/pending/`):** `bare_s4s5_099_e55q_r27q_50ns` (`priority_score: 610`) + 9 bare-binder `50 ns` MDs (`priority_score: 609..601`, `bare_protein: true, protein_only_dcd: true`).

## Driver / NVML Status (Resolved `2026-12-03 10:44 CST`)
- **Active Driver / CUDA:** NVIDIA Driver `580.178.04`, CUDA `13.0`, NVML healthy (`0` mismatch).
- **Package Hold Applied:** All 20 `nvidia*` / `libnvidia*` packages locked via `sudo apt-mark hold` (`apt-mark showhold` verified), preventing future `unattended-upgrade` NVML mismatches.
- **Sudo Check:** `dongli` has passwordless `sudo` (`sudo -n true` -> `YES`).

## Scheduler Integration (`linuxbox`)
- **Service:** `gpu-cluster-scheduler.service` on `linuxbox` (`glyco_binders/scripts/gpu_cluster_scheduler.py`, queue `glyco_binders/runs/wave15_multivalent_s4lock/cluster_queue/`)
- **State / Logs:** `glyco_binders/logs/cluster_status.json` and `glyco_binders/logs/cluster_events.jsonl`
- **Current Node Status:** `HOST_NVML_RECOVERED` logged (`nvml_error=false`, `reachable=true`, `capabilities=['md']`). `#20` (`PID 2214`, `cloud:0`), `#18` (`PID 26958`, `cloud:1`), and `#2` (`PID 2213`, `cloud:3`) are tracked in `cluster_queue/running/`; `cloud:2` is locked in `reserved_gpus.json` (`PI manual testing`).
