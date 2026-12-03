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

## Active Jobs & GPU Allocation (`2026-12-03 11:29 CST` / `03:29 UTC`)
- **GPU 0 (RUNNING — Bare-Protein 50 ns MD):** `bare_s4s5_099_e55q_r27q_50ns` (`099_E55Q_R27Q`) — **PID `47872`** (outer bash `47870`), `CUDA`, `80%` util, `490 MiB`, `221 W`, `0.10 ns / 50.0 ns` (`527 ns/day` instantaneous, `468.93 ns/day` rolling, **ETA ~2.3 h**).
  - Out dir: `/data/dongli/protein-design/glyco_binders/runs/bare_s4s5_md/099_e55q_r27q_50ns/bare_s4s5_099_e55q_r27q/`
  - Log: `/data/dongli/protein-design/glyco_binders/runs/bare_s4s5_md/099_e55q_r27q_50ns.log`
- **GPU 1 (RUNNING — Migrated from `work:0`):** `#18 MG3Db_S1a_SMP2_MCMC6h` (`md_h3s1_mg3db_s1a_mcmc6h_n624_a3g3f_50ns`) — **PID `26958`**, `13.95 ns / 50 ns` (`142.05 ns/day`), `70%` util, `810 MiB`, `297 W`.
- **GPU 2 (RESERVED FOR PI TESTING):** Locked in `reserved_gpus.json` (`reason: reserved:PI manual testing`). Currently running PI's manual `af3` test (`PID 45302`, `4570 MiB`, `38%` util). **DO NOT dispatch automated jobs or touch GPU 2.**
- **GPU 3 (RUNNING):** `#2 Gal3WT_Rib` (`md_arm2_wt_gal3c_s1_rib_bb07_sol02_hbnet5h_n624_a3g3f_50ns`) — **PID `2213`**, `6.90 ns / 50 ns` (`148.61 ns/day`), `84%` util, `772 MiB`, `286 W`.

## Staged Bare-Protein MD Queue (`2026-12-03 11:29 CST`)
- **Paused & Requeued (`priority_score: 550` in `cluster_queue/pending/`):** `#20 MG3H3c_S1b` (`md_h3s1_mg3h3c_s1b_hbnet5h_n624_a3g3f_50ns`, `5.0000 ns` checkpoint / `7.45 ns` live) cleanly stopped (`SIGTERM` on `PID 2214`) to yield GPU 0 to `099_E55Q_R27Q`.
- **Pending Bare-Protein MDs (`priority_score: 609..601` in `cluster_queue/pending/`):** `9` bare-binder `50 ns` MDs (`BB25-A`, `BB23-A`, `BB27-A`, `BB01-A`, `BB02-A`, `BB26-A`, `052_K64A_S35G`, `BB28-A`, `BB24-A`) staged under `/data/dongli/protein-design/glyco_binders/runs/bare_s4s5_md/inputs/` on `linuxbox` & `cloud`.
- **Note on `gpu-cluster-scheduler.service`:** Restarted on `linuxbox` at `11:29 CST` so it picks up `run_work_queue.py` (`11:17 CST` edit adding `bare_protein`/`protein_only_dcd` into `md_job_config.json`), and restored `bare_s4s5_bb25_a_50ns` to `pending/`.

## Driver / NVML Status (Resolved `2026-12-03 10:44 CST`)
- **Active Driver / CUDA:** NVIDIA Driver `580.178.04`, CUDA `13.0`, NVML healthy (`0` mismatch).
- **Package Hold Applied:** All 20 `nvidia*` / `libnvidia*` packages locked via `sudo apt-mark hold` (`apt-mark showhold` verified), preventing future `unattended-upgrade` NVML mismatches.
- **Sudo Check:** `dongli` has passwordless `sudo` (`sudo -n true` -> `YES`).

## Scheduler Integration (`linuxbox`)
- **Service:** `gpu-cluster-scheduler.service` on `linuxbox` (`glyco_binders/scripts/gpu_cluster_scheduler.py`, queue `glyco_binders/runs/wave15_multivalent_s4lock/cluster_queue/`)
- **State / Logs:** `glyco_binders/logs/cluster_status.json` and `glyco_binders/logs/cluster_events.jsonl`
- **Current Node Status:** `HOST_NVML_RECOVERED` logged (`nvml_error=false`, `reachable=true`, `capabilities=['md']`). `099_E55Q_R27Q` (`PID 47872`, `cloud:0`), `#18` (`PID 26958`, `cloud:1`), and `#2` (`PID 2213`, `cloud:3`) are tracked in `cluster_queue/running/`; `cloud:2` is locked in `reserved_gpus.json` (`PI manual testing`).
