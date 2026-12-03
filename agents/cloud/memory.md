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

## Jobs Paused for Reboot (`2026-12-03 10:34 CST` / `02:34 UTC`)
All 4 MDs and the GPU 0 wrapper (`PID 13134`) were cleanly stopped with `SIGTERM` (`ps -u dongli` verified **0** OpenMM/wrapper processes remaining; `#4 100ns_ext` was NOT spawned). All 4 configs have `resume_checkpoint: true`, `checkpoint_every_ns: 2.5`, and intact checkpoints (`state.chk`, `state.xml`, `system.xml`, `solvated.pdb`, `ckpt_meta.json`, `traj.dcd`, `state.csv`).

- **GPU 0 (`#20 MG3H3c_S1b`):** `md_h3s1_mg3h3c_s1b_hbnet5h_n624_a3g3f_50ns` (was PID `13138`, wrapper `13134`, ~`176.37 ns/day`)
  - Out dir: `/data/dongli/protein-design/glyco_binders/runs/mini_gal3_div_75_120/s1_h3_elbow_colab/md_out/md_h3s1_mg3h3c_s1b_hbnet5h_n624_a3g3f_50ns/pos_n624_a3g3f/`
  - Checkpoint: `2.5000 ns` (step `833333`, `state.chk` `30,531,262 B`, `state.xml` `33,149,419 B`, `2026-12-03 10:22 CST`); live `.dcd`/`.csv` reached `3.9501 ns` (step `1316693`, `dcd` `190,510,040 B`, `csv` `5,454 B`).
- **GPU 1 (`#22 MG3H3c_S1c`):** `md_h3s1_mg3h3c_s1c_mcmc6h_n624_a3g3f_50ns` (was PID `13135`, ~`168.04 ns/day`)
  - Out dir: `/data/dongli/protein-design/glyco_binders/runs/mini_gal3_div_75_120/s1_h3_elbow_colab/md_out/md_h3s1_mg3h3c_s1c_mcmc6h_n624_a3g3f_50ns/pos_n624_a3g3f/`
  - Checkpoint: `2.5000 ns` (step `833333`, `state.chk` `31,710,526 B`, `state.xml` `34,418,762 B`, `2026-12-03 10:23 CST`); live `.dcd`/`.csv` reached `3.8001 ns` (step `1266692`, `dcd` `190,531,364 B`, `csv` `5,219 B`).
- **GPU 2 (`#6 MG3_S2b`):** `md_fht_s2_cp_bb11_sol02_cctri4h_n624_a3g3f_50ns` (was PID `13136`, ~`163.82 ns/day`)
  - Out dir: `/data/dongli/protein-design/glyco_binders/runs/fixed_head_trimer_rfd4/md_out/md_fht_s2_cp_bb11_sol02_cctri4h_n624_a3g3f_50ns/pos_n624_a3g3f/`
  - Checkpoint: `2.5000 ns` (step `833333`, `state.chk` `31,331,646 B`, `state.xml` `33,907,648 B`, `2026-12-03 10:23 CST`); live `.dcd`/`.csv` reached `3.7001 ns` (step `1233358`, `dcd` `183,247,660 B`, `csv` `5,101 B`).
- **GPU 3 (`#2 Gal3WT_Rib`):** `md_arm2_wt_gal3c_s1_rib_bb07_sol02_hbnet5h_n624_a3g3f_50ns` (was PID `13137`, ~`152.10 ns/day`)
  - Out dir: `/data/dongli/protein-design/glyco_binders/runs/wt_gal3c_trimer_s1/md_out/md_arm2_wt_gal3c_s1_rib_bb07_sol02_hbnet5h_n624_a3g3f_50ns/pos_n624_a3g3f/`
  - Checkpoint: `2.5000 ns` (step `833333`, `state.chk` `35,115,710 B`, `state.xml` `38,154,111 B`, `2026-12-03 10:25 CST`); live `.dcd`/`.csv` reached `3.4001 ns` (step `1133356`, `dcd` `189,241,012 B`, `csv` `4,692 B`).

### Post-Reboot Resume Commands (Run After `sudo apt-mark hold nvidia-* libnvidia-*` & `nvidia-smi` Check)
- **GPU 0 (with `#4 100ns_ext` chained after `#20`):**
  `nohup bash -c 'export CUDA_VISIBLE_DEVICES=0 TMPDIR=/data/dongli/tmp/gpu0 CUDA_CACHE_PATH=/data/dongli/tmp/nvcache_gpu0; /data/miniforge3/envs/openmm/bin/python -u /data/dongli/protein-design/md_runs/run_one_md.py md_h3s1_mg3h3c_s1b_hbnet5h_n624_a3g3f_50ns >> /data/dongli/protein-design/md_runs/logs/md_h3s1_mg3h3c_s1b_hbnet5h_n624_a3g3f_50ns.log 2>&1; rc=$?; echo "[gpu0] #20 exited with $rc at $(date -u +%FT%TZ)" >> /data/dongli/protein-design/md_runs/logs/gpu0_queue.log; while [ ! -f /data/dongli/protein-design/md_runs/.bb02_ckpt_ready ]; do sleep 10; done; /data/miniforge3/envs/openmm/bin/python -u /data/dongli/protein-design/md_runs/run_one_md.py md_fht_s2_cp_bb02_sol02_hbnet5h_n624_a3g3f_100ns_ext >> /data/dongli/protein-design/md_runs/logs/md_fht_s2_cp_bb02_sol02_hbnet5h_n624_a3g3f_100ns_ext.log 2>&1; echo "[gpu0] #4 exited with $? at $(date -u +%FT%TZ)" >> /data/dongli/protein-design/md_runs/logs/gpu0_queue.log' >/dev/null 2>&1 &`
- **GPU 1:** `CUDA_VISIBLE_DEVICES=1 TMPDIR=/data/dongli/tmp/gpu1 CUDA_CACHE_PATH=/data/dongli/tmp/nvcache_gpu1 nohup /data/miniforge3/envs/openmm/bin/python -u /data/dongli/protein-design/md_runs/run_one_md.py md_h3s1_mg3h3c_s1c_mcmc6h_n624_a3g3f_50ns >> /data/dongli/protein-design/md_runs/logs/md_h3s1_mg3h3c_s1c_mcmc6h_n624_a3g3f_50ns.log 2>&1 &`
- **GPU 2:** `CUDA_VISIBLE_DEVICES=2 TMPDIR=/data/dongli/tmp/gpu2 CUDA_CACHE_PATH=/data/dongli/tmp/nvcache_gpu2 nohup /data/miniforge3/envs/openmm/bin/python -u /data/dongli/protein-design/md_runs/run_one_md.py md_fht_s2_cp_bb11_sol02_cctri4h_n624_a3g3f_50ns >> /data/dongli/protein-design/md_runs/logs/md_fht_s2_cp_bb11_sol02_cctri4h_n624_a3g3f_50ns.log 2>&1 &`
- **GPU 3:** `CUDA_VISIBLE_DEVICES=3 TMPDIR=/data/dongli/tmp/gpu3 CUDA_CACHE_PATH=/data/dongli/tmp/nvcache_gpu3 nohup /data/miniforge3/envs/openmm/bin/python -u /data/dongli/protein-design/md_runs/run_one_md.py md_arm2_wt_gal3c_s1_rib_bb07_sol02_hbnet5h_n624_a3g3f_50ns >> /data/dongli/protein-design/md_runs/logs/md_arm2_wt_gal3c_s1_rib_bb07_sol02_hbnet5h_n624_a3g3f_50ns.log 2>&1 &`

## Known Quirk & Action Item (Driver / NVML Mismatch)
- **Incident (`2026-12-03 10:15 CST`):** Ubuntu `unattended-upgrade` updated `nvidia-utils-580` / `libnvidia-compute-580` to `580.178.04` while the running kernel module remains `580.173.02`.
- **Impact:** `nvidia-smi` / NVML fail with `Driver/library version mismatch`, causing the cloud provider dashboard to show `0%` GPU utilization. **New CUDA processes fail initialization** until reboot.
- **Sudo Check (`2026-12-03 10:34 CST`):** `dongli` has passwordless `sudo` (`sudo -n true` -> `YES`).
- **Remediation:** PI rebooting `cloud` now (`2026-12-03 10:35 CST`); after reboot, verify `nvidia-smi`, run `sudo apt-mark hold nvidia-* libnvidia-*`, and resume all 4 MDs from their `2.50 ns` checkpoints.

## Scheduler Integration (`linuxbox`)
- **Service:** `gpu-cluster-scheduler.service` on `linuxbox` (`glyco_binders/scripts/gpu_cluster_scheduler.py`)
- **State / Logs:** `glyco_binders/logs/cluster_status.json` and `glyco_binders/logs/cluster_events.jsonl`
- **Current Node Status:** Marks `cloud` as `nvml_error=True` until reboot.
