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

## Active Jobs (Verified `2026-12-03 10:32 CST`)
- **GPU 0:** `#20 MG3H3c_S1b` — PID `13138`, ~`176 ns/day` (wrapper PID `13134` chains `#4 100ns_ext`)
- **GPU 1:** `#22 MG3H3c_S1c` — PID `13135`, ~`168 ns/day`
- **GPU 2:** `#6 MG3_S2b` — PID `13136`, ~`164 ns/day`
- **GPU 3:** `#2 Gal3WT_Rib` — PID `13137`, ~`152 ns/day`
- **Progress (`2026-12-03 10:32 CST`):** All 4 jobs advancing cleanly (`3.15–3.70 ns / 50 ns`).

## Known Quirk & Action Item (Driver / NVML Mismatch)
- **Incident (`2026-12-03 10:15 CST`):** Ubuntu `unattended-upgrade` updated `nvidia-utils-580` / `libnvidia-compute-580` to `580.178.04` while the running kernel module remains `580.173.02`.
- **Impact:** `nvidia-smi` / NVML fail with `Driver/library version mismatch`, causing the cloud provider dashboard to show `0%` GPU utilization even though the 4 existing CUDA MD contexts continue running at full speed. **New CUDA processes will fail initialization** until reboot.
- **Planned Remediation (Wait for PI Approval / Completion):** Once the 4 active 50 ns MDs finish (~`5–6 PM CST` on `2026-12-03`, and check wrapper `13134` chaining `#4 100ns_ext` before rebooting!), reboot `cloud` once (with PI approval) and pin NVIDIA packages (`sudo apt-mark hold nvidia-* libnvidia-*`).

## Scheduler Integration (`linuxbox`)
- **Service:** `gpu-cluster-scheduler.service` on `linuxbox` (`glyco_binders/scripts/gpu_cluster_scheduler.py`)
- **State / Logs:** `glyco_binders/logs/cluster_status.json` and `glyco_binders/logs/cluster_events.jsonl`
- **Current Node Status:** Marks `cloud` as `nvml_error=True` until reboot.
