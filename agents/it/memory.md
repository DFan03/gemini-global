# IT / Ops Agent Memory (`<= 30` lines, strictly project-agnostic)

- **Systemd User Daemons:** Autonomous services use `Restart=always`, `RestartSec=10`; verify with `systemctl --user show <unit> --property=ActiveState,SubState,MainPID,NRestarts`. Only auto-restart units explicitly marked `"auto_restart": true` in `runs/fleet_registry.json`.
- **Atomic State & Deduplication:** Use `.claim_` / `.tmp` + `os.replace()` for all queue claims and watchdog state files so concurrent pollers never corrupt JSON or double-claim tasks.
- **Non-Blocking SSH Hygiene:** Always pass `-o BatchMode=yes -o ConnectTimeout=10` on every SSH hop (including nested `ssh <jump> "ssh -o BatchMode=yes -o ConnectTimeout=10 <host> ..."`). Never allow interactive password/hostkey prompts inside watchdogs.
- **Colab Keep-Warm Invariant:** Never auto-close live warmed Colab sessions between waves (`auto_stop_on_idle=False`); alert only on `COLAB_FAILED` count increases, `COLAB_DROPPED` active-slot losses, `QUEUE_LOW`, or `QUEUE_DRAINED`.
- **GPU Isolation:** Strictly skip every index listed in `forbidden_gpus` and never inspect or kill foreign users' PIDs.
- **Delta-Only Wakeups:** Report real state transitions once, re-arm `fleet_watchdog.py` (`IsDaemon=False`), and park at `0` tokens in `swarm_wait`.
- **Multi-GPU Fleet Coverage & Dynamic Dispatch:** Register all authorized GPU hosts (with `forbidden_gpus` for foreign users) in `runs/fleet_registry.json`, keep `fleet_watchdog.py` alive under `systemd --user` (`Restart=always`), ensure `"active_campaign": true` in `runs/resume_state.json` so `gpu_idle_hook.py` is active, and dispatch via dynamic `nvidia-smi` GPU discovery + `fcntl.flock` per-GPU slots instead of hardcoded `--assert-gpu-id` FIFO waiters.
