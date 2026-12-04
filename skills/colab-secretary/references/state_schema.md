# Colab Secretary State & Handover Schema

## 1. Persistent Daily CU Ledger (`colab_cu_ledger.json`)
Default path on `linuxbox`: `/home/mini/protein-design/glyco_binders/logs/colab_cu_ledger.json` (fallback on other machines: `~/.config/colab-cli/colab_cu_ledger.json`, configurable via `--ledger-path`).

Keyed by local calendar date `YYYY-MM-DD`:
```json
{
  "2026-11-30": {
    "date": "2026-11-30",
    "start_balance_cu": 2534.01,
    "starting_balance_cu": 2534.01,
    "last_balance_cu": 2534.01,
    "latest_balance_cu": 2534.01,
    "cu_burned_today": 0.0,
    "first_seen_utc": "2026-11-30T02:23:00Z",
    "updated_local": "2026-11-30T10:23:00+08:00",
    "updated_utc": "2026-11-30T02:23:00Z"
  }
}
```
- `start_balance_cu` / `starting_balance_cu` is locked on the first observation of that local `YYYY-MM-DD` (never overwritten later in the day).
- `cu_burned_today = round(max(0.0, start_balance_cu - last_balance_cu), 2)`.
- Both `colab_secretary_status.py` and `colab_pool_manager.py` share this exact file schema compatibly.

## 2. Optional Pool Manager Status (`colab_pool_status.json` / `pool_status.json`)
Written atomically by `colab_pool_manager.py` (default `/home/mini/protein-design/glyco_binders/logs/colab_pool_status.json`, fallback `glyco_binders/runs/colab_pool_queue/pool_status.json`, passed via `--pool-status-json`):
- `updated_utc`, `daemon_pid`, `keep_alive` (`true` when `auto_stop_on_idle=false`), `auto_stop_on_idle`, `idle_alert_sec` (`120.0`).
- `idle_needs_work` (bool) & `needs_work_slots` (list of live slots sitting empty `> 120s`).
- `max_slots`, `gpu_priority` (`["G4", "L4", "A100"]`), `md_gpu_priority` (`["G4", "A100", "L4"]`), `alloc_gpu_tiers` (`["G4", "L4", "A100"]`; ZERO `H100`, ZERO long-term `T4`). Legacy logs mentioning `"H100"` with count `0` remain parse-compatible.
- `queue_counts`: `pending`, `running`, `done`, `failed`, `pending_by_priority` (`high`, `normal`, `backfill`), `pending_by_type` (`af3_validate`, `af3h`, `md`).
- `active_slots` & `inactive_slots`: per-slot `slot_name`, `state`, `gpu_tier`, `endpoint`, `current_job_id`, `idle_s`, `idle_needs_work`, `last_error`.

## 3. `colab_secretary_status.py --json` Output & Alerts
Top-level fields: `timestamp_utc`, `timestamp_local`, `daily_floor_cu`, `min_hourly_rate_cu_hr`, `cu_burned_today`, `usage_rate_cu_hr`, `balance_cu`, `active_assignments`, `active_sessions`, `ledger`, `pool_status`, `alerts`.
Alert codes:
- `IDLE_VM_NEEDS_WORK` (`high`): a live VM finished or sat empty `> 120s` — wake Main immediately to push next batch or backfill.
- `OPEN_SLOTS_WITH_PENDING_WORK` (`medium`): `pending > 0` while `active_assignments < max_slots`.
- `BURN_FLOOR_LAG` (`medium`): `usage_rate_cu_hr < 16.67` (`400 CU / 24h`) while queued/running work exists and `cu_burned_today < 400`.
- `UNMANAGED_LIVE_SESSION` (`medium`): live Colab VM(s) active with no `pool_status.json` tracking them.
- `COLAB_QUERY_ERROR` (`warn`): `colab sessions` or `colab usage` failed.

## 4. `<= 55`-Turn Respawn Handover Checklist
Before retiring at turn `~50–55`:
1. Run `python3 ~/.gemini/skills/colab-secretary/scripts/colab_secretary_status.py --json` so `colab_cu_ledger.json` is freshly checkpointed on disk.
2. Cancel any active background event-listener task via `manage_task(Action="kill", TaskId=...)` so duplicate listeners do not overlap across secretary generations.
3. `send_message` to Main with: current `balance_cu`, `cu_burned_today`, `usage_rate_cu_hr`, active slot endpoints/GPUs, current job/queue summary, any active `--pool-status-json` path, and `"COLAB SECRETARY HANDOVER: ~50 turns reached — please spawn fresh Hydrogen-Colab-Secretary (Model='flash') now."`
