# Cloud Compute Server (`cloud`) — Verified Global Infrastructure Memory

## Access & Hardware
- **Host / SSH Path:** `cloud` (accessed directly from `prd-ai` via `ssh cloud`, or from user laptops via `ProxyJump prd-ai`; `linuxbox` retired)
- **Hostname:** `sa7uyi6w.vm`
- **User:** `dongli`
- **GPUs:** `4× RTX 4090` (`24 GB` VRAM each, GPUs 0–3)

## Storage, Environments & Directory Layout
- **Disk:** `/data` (~`181 GiB` free at launch)
- **OpenMM Environment:** OpenMM `8.6.1` CUDA at `/data/miniforge3/envs/openmm/bin/python`
- **Tools & Weights:** Synced under `/data/tools/` and `/data/weights/`
- **Per-Project Workspaces:** `/data/dongli/<project_dir>/` (e.g., `/data/dongli/protein-design/`; see `<project_root>/.agents/memory/cloud.md` for active jobs and run paths).

## Driver / NVML Status (Resolved `2026-12-03`)
- **Active Driver / CUDA:** NVIDIA Driver `580.178.04`, CUDA `13.0`, NVML healthy (`0` mismatch).
- **Package Hold Applied:** All 20 `nvidia*` / `libnvidia*` packages locked via `sudo apt-mark hold` (`apt-mark showhold` verified), preventing future `unattended-upgrade` NVML mismatches.
- **Sudo Check:** `dongli` has passwordless `sudo` (`sudo -n true` -> `YES`).

## Scheduler & Shared Monitoring Integration
- **Scheduler Service:** `gpu-cluster-scheduler.service` (`gpu_cluster_scheduler.py`; host/path configured in `<project_root>/.agents/memory/cloud.md`; `linuxbox` retired — run orchestration on `prd-ai` or compute on `work`/`cloud`).
- **Project Queue & Logs:** Configured per project (see `<project_root>/.agents/memory/cloud.md` for active queue dir, `reserved_gpus.json`, `cluster_status.json`, and `cluster_events.jsonl`).
- **Live Dashboard (`pw` on `cloud`):** Bash function `pw` in `/etc/profile.d/protein-design.sh` runs `watch -n 1 -c -t /data/shared/bin/pd_watch.sh` (`chmod 755`, backup `/data/shared/bin/pd_watch.sh.bak_20261203`). Shows live GPU/VRAM telemetry, per-user active GPU/CPU jobs (`USER` column + foreign GPU job labels), and **Shared Pending Queue (All Users)**.
- **Shared Queue Directory (`/data/shared_gpu_queue/`):** Sticky world-writable directory (`chmod 1777`) where any user can publish `<username>_queue.json` (`chmod 644`; fields: `user`, `project`, `updated_at`, `running`, `pending`) for cross-user visibility in `pw`. `gpu_cluster_scheduler.py` publishes `/data/shared_gpu_queue/dongli_queue.json` on queue change or every `~55–60s` (best-effort, zero secrets).
