#!/usr/bin/env python3
"""Universal zero-token blocking fleet watchdog for systemd, SSH GPUs, Colab pools, and logs."""
from __future__ import annotations

import argparse
import glob
import json
import os
import shlex
import subprocess
import time
from pathlib import Path
from typing import Any

REMOTE_PROBE_PY = r"""
import glob, json, os, subprocess

log_paths = json.loads(os.environ.get("FW_LOG_PATHS_JSON", "[]"))
gpus = {}
uuid_to_idx = {}
gpu_err = None
try:
    out = subprocess.check_output(
        ["nvidia-smi", "--query-gpu=index,uuid,utilization.gpu,memory.used", "--format=csv,noheader,nounits"],
        text=True,
        stderr=subprocess.PIPE,
    )
    for line in out.splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) == 4 and parts[0].isdigit():
            idx = int(parts[0])
            uuid = parts[1]
            uuid_to_idx[uuid] = idx
            gpus[str(idx)] = {
                "util_pct": int(parts[2]) if parts[2].isdigit() else None,
                "mem_mib": int(parts[3]) if parts[3].isdigit() else None,
                "pids": [],
                "pids_count": 0,
            }
except Exception as exc:
    gpu_err = str(exc)

if gpus:
    try:
        apps = subprocess.check_output(
            ["nvidia-smi", "--query-compute-apps=gpu_uuid,pid,used_memory", "--format=csv,noheader,nounits"],
            text=True,
            stderr=subprocess.DEVNULL,
        )
        for line in apps.splitlines():
            parts = [p.strip() for p in line.split(",")]
            if len(parts) >= 2 and parts[0] in uuid_to_idx:
                idx = str(uuid_to_idx[parts[0]])
                pid = int(parts[1]) if parts[1].isdigit() else parts[1]
                gpus[idx]["pids"].append(pid)
                gpus[idx]["pids_count"] = len(gpus[idx]["pids"])
    except Exception:
        pass

logs = {}
for spec in log_paths:
    matches = sorted(glob.glob(spec["path"]))
    mtime = None
    matched_path = spec["path"]
    if matches:
        newest = max(matches, key=lambda p: os.path.getmtime(p))
        matched_path = newest
        mtime = os.path.getmtime(newest)
    logs[spec["name"]] = {"path": matched_path, "exists": bool(matches), "mtime": mtime}

print(json.dumps({"gpus": gpus, "gpu_error": gpu_err, "logs": logs}))
"""


def atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    """Write JSON atomically via temp file + os.replace."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def load_json_safe(path: Path, default: dict[str, Any]) -> dict[str, Any]:
    """Load JSON file or return a copy of default if missing/corrupt."""
    if not path.exists():
        return json.loads(json.dumps(default))
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else json.loads(json.dumps(default))
    except Exception:
        return json.loads(json.dumps(default))


def build_ssh_command(host: str, host_cfg: dict[str, Any], remote_cmd: str) -> list[str]:
    """Build local bash or single/multi-hop BatchMode SSH command."""
    if host == "local" or host_cfg.get("local"):
        return ["bash", "-lc", remote_cmd]
    target = str(host_cfg.get("ssh_target") or host)
    ssh_via = str(host_cfg.get("ssh_via") or "").strip()
    hops = [h.strip() for h in ssh_via.split("->") if h.strip()] if ssh_via else []
    hops.append(target)

    # Wrap nested SSH commands from innermost target outward.
    wrapped = remote_cmd
    for idx in range(len(hops) - 1, 0, -1):
        wrapped = f"ssh -o BatchMode=yes -o ConnectTimeout=10 {shlex.quote(hops[idx])} {shlex.quote(wrapped)}"
    return ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", hops[0], wrapped]


def normalize_services(raw: Any) -> list[dict[str, Any]]:
    """Normalize systemd_services entries to dicts."""
    out: list[dict[str, Any]] = []
    for item in raw or []:
        if isinstance(item, str):
            out.append({"unit": item, "auto_restart": False, "crash_loop_restarts": 3})
        elif isinstance(item, dict) and item.get("unit"):
            out.append({
                "unit": str(item["unit"]),
                "auto_restart": bool(item.get("auto_restart", False)),
                "crash_loop_restarts": int(item.get("crash_loop_restarts", 3)),
            })
    return out


def normalize_hosts(raw: Any) -> dict[str, dict[str, Any]]:
    """Normalize hosts config (dict or list) into {host_name: cfg}."""
    if isinstance(raw, dict):
        return {str(k): (dict(v) if isinstance(v, dict) else {}) for k, v in raw.items()}
    if isinstance(raw, list):
        out: dict[str, dict[str, Any]] = {}
        for item in raw:
            if isinstance(item, dict) and item.get("name"):
                out[str(item["name"])] = dict(item)
        return out
    return {}


def probe_systemd_service(unit: str) -> dict[str, Any]:
    """Query systemd --user unit properties cleanly."""
    cmd = [
        "systemctl",
        "--user",
        "show",
        unit,
        "--property=ActiveState,SubState,MainPID,NRestarts,ExecMainStatus",
        "--no-pager",
    ]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
    except Exception as exc:
        return {"unit": unit, "probe_error": str(exc), "is_active": False}
    if res.returncode != 0:
        return {"unit": unit, "probe_error": res.stderr.strip() or f"rc={res.returncode}", "is_active": False}

    props: dict[str, str] = {}
    for line in res.stdout.splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            props[k.strip()] = v.strip()

    active_state = props.get("ActiveState", "unknown")
    sub_state = props.get("SubState", "unknown")
    main_pid = int(props["MainPID"]) if props.get("MainPID", "").isdigit() else 0
    n_restarts = int(props["NRestarts"]) if props.get("NRestarts", "").isdigit() else 0
    is_active = active_state == "active" and sub_state not in ("failed", "dead")
    return {
        "unit": unit,
        "active_state": active_state,
        "sub_state": sub_state,
        "main_pid": main_pid,
        "n_restarts": n_restarts,
        "is_active": is_active,
    }


def probe_host(host: str, host_cfg: dict[str, Any], log_specs: list[dict[str, Any]]) -> dict[str, Any]:
    """Probe GPUs and host-local log mtimes via local shell or BatchMode SSH."""
    env_json = json.dumps([{"name": s["name"], "path": s["path"]} for s in log_specs])
    remote_cmd = f"FW_LOG_PATHS_JSON={shlex.quote(env_json)} python3 -c {shlex.quote(REMOTE_PROBE_PY)}"
    cmd = build_ssh_command(host, host_cfg, remote_cmd)
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    except subprocess.TimeoutExpired as exc:
        return {"probe_error": f"timeout ({exc.timeout}s)", "gpus": {}, "logs": {}}
    except Exception as exc:
        return {"probe_error": str(exc), "gpus": {}, "logs": {}}

    if res.returncode != 0:
        return {"probe_error": res.stderr.strip() or f"rc={res.returncode}", "gpus": {}, "logs": {}}
    lines = [ln for ln in res.stdout.splitlines() if ln.strip()]
    if not lines:
        return {"probe_error": "empty probe output", "gpus": {}, "logs": {}}
    try:
        return json.loads(lines[-1])
    except json.JSONDecodeError as exc:
        return {"probe_error": f"invalid JSON: {exc}", "gpus": {}, "logs": {}}


def probe_colab_pool(cfg: dict[str, Any] | None) -> dict[str, Any] | None:
    """Read queue directory counts and Colab pool_status.json."""
    if not cfg:
        return None
    status_path_raw = cfg.get("pool_status_path") or cfg.get("pool_status")
    queue_dir_raw = cfg.get("queue_dir")
    threshold = int(cfg.get("queue_low_threshold", 5))

    pool_status: dict[str, Any] | None = None
    if status_path_raw:
        sp = Path(str(status_path_raw))
        if sp.exists():
            pool_status = load_json_safe(sp, {})

    dir_counts: dict[str, int] | None = None
    if queue_dir_raw:
        qd = Path(str(queue_dir_raw))
        if qd.exists():
            dir_counts = {}
            for sub in ("pending", "running", "done", "failed"):
                sd = qd / sub
                if sd.is_dir():
                    dir_counts[sub] = sum(
                        1 for p in sd.iterdir() if p.is_file() and p.suffix == ".json" and not p.name.startswith(".")
                    )
                else:
                    dir_counts[sub] = 0

    qc = dir_counts if dir_counts is not None else ((pool_status or {}).get("queue_counts") or {})
    active_slots = (pool_status or {}).get("active_slots")
    return {
        "pending": int(qc.get("pending", 0) or 0),
        "running": int(qc.get("running", 0) or 0),
        "done": int(qc.get("done", 0) or 0),
        "failed": int(qc.get("failed", 0) or 0),
        "active_slots": len(active_slots) if isinstance(active_slots, list) else None,
        "queue_low_threshold": threshold,
        "updated_utc": (pool_status or {}).get("updated_utc"),
        "pool_state": (pool_status or {}).get("state"),
    }


def _probe_local_log(spec: dict[str, Any]) -> dict[str, Any]:
    """Check local log glob mtime and optional PID liveness."""
    matches = sorted(glob.glob(str(spec["path"])))
    mtime = None
    matched_path = str(spec["path"])
    if matches:
        newest = max(matches, key=lambda p: os.path.getmtime(p))
        matched_path = newest
        mtime = os.path.getmtime(newest)
    pid_alive = None
    if spec.get("pid") is not None:
        rc = subprocess.run(["ps", "-p", str(spec["pid"])], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        pid_alive = rc.returncode == 0
    return {"path": matched_path, "exists": bool(matches), "mtime": mtime, "pid_alive": pid_alive}


def _eval_services(
    services_cfg: list[dict[str, Any]],
    service_probes: dict[str, dict[str, Any]],
    state: dict[str, Any],
    colab: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    svc_state = state.setdefault("services", {})
    stopped_by_pi = bool(colab and str(colab.get("pool_state") or "").upper() == "STOPPED_BY_PI")
    for cfg in services_cfg:
        unit = cfg["unit"]
        probe = service_probes.get(unit, {})
        st = svc_state.setdefault(unit, {"n_restarts": None, "down_alerted": False})
        allow_auto_restart = bool(cfg["auto_restart"]) and not stopped_by_pi
        if probe.get("probe_error"):
            if not st.get("down_alerted"):
                events.append({
                    "type": "SERVICE_DOWN",
                    "unit": unit,
                    "reason": f"probe_error: {probe['probe_error']}",
                    "auto_restart": allow_auto_restart,
                })
                st["down_alerted"] = True
            continue

        n_restarts = int(probe.get("n_restarts", 0))
        prev_restarts = st.get("n_restarts")
        delta_restarts = (n_restarts - prev_restarts) if prev_restarts is not None and n_restarts >= prev_restarts else 0
        st["n_restarts"] = n_restarts

        crash_loop = delta_restarts >= cfg["crash_loop_restarts"]
        is_active = bool(probe.get("is_active"))
        if not is_active or crash_loop:
            if not st.get("down_alerted"):
                events.append({
                    "type": "SERVICE_DOWN",
                    "unit": unit,
                    "reason": "crash_loop" if crash_loop else f"{probe.get('active_state')}/{probe.get('sub_state')}",
                    "auto_restart": allow_auto_restart,
                    "active_state": probe.get("active_state"),
                    "sub_state": probe.get("sub_state"),
                    "main_pid": probe.get("main_pid"),
                    "n_restarts": n_restarts,
                    "delta_restarts": delta_restarts,
                })
                st["down_alerted"] = True
        else:
            st["down_alerted"] = False
    return events


def _eval_colab(colab: dict[str, Any] | None, state: dict[str, Any]) -> list[dict[str, Any]]:
    if colab is None:
        return []
    events: list[dict[str, Any]] = []
    cs = state.setdefault("colab", {
        "prev_failed": None,
        "prev_active_slots": None,
        "queue_low_alerted": False,
        "queue_drained_alerted": False,
        "had_work": False,
    })

    failed = colab["failed"]
    prev_failed = cs.get("prev_failed")
    if prev_failed is not None and failed > prev_failed:
        events.append({
            "type": "COLAB_FAILED",
            "prev_failed": prev_failed,
            "failed": failed,
            "delta": failed - prev_failed,
        })
    cs["prev_failed"] = failed

    active_slots = colab.get("active_slots")
    prev_slots = cs.get("prev_active_slots")
    if active_slots is not None:
        if prev_slots is not None and active_slots < prev_slots:
            events.append({
                "type": "COLAB_DROPPED",
                "prev_active_slots": prev_slots,
                "active_slots": active_slots,
                "dropped": prev_slots - active_slots,
                "pending": colab["pending"],
            })
        cs["prev_active_slots"] = active_slots

    pending = colab["pending"]
    running = colab["running"]
    threshold = colab["queue_low_threshold"]
    if 0 < pending <= threshold:
        if not cs.get("queue_low_alerted"):
            events.append({"type": "QUEUE_LOW", "pending": pending, "running": running, "threshold": threshold})
            cs["queue_low_alerted"] = True
    else:
        cs["queue_low_alerted"] = False

    has_work = (pending > 0) or (running > 0)
    if has_work:
        cs["had_work"] = True
        cs["queue_drained_alerted"] = False
    elif cs.get("had_work") and not cs.get("queue_drained_alerted"):
        events.append({"type": "QUEUE_DRAINED", "done": colab["done"], "failed": failed})
        cs["queue_drained_alerted"] = True

    return events


def _eval_hosts(
    hosts_cfg: dict[str, dict[str, Any]],
    host_probes: dict[str, dict[str, Any]],
    pending_work: int,
    default_idle_s: float,
    now: float,
    state: dict[str, Any],
) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    gpus_state = state.setdefault("gpus", {})
    host_err_state = state.setdefault("host_errors", {})

    # Prune hosts and GPUs removed from fleet_registry.json so stale idle timers never persist.
    active_gpu_keys: set[str] = set()
    for host, cfg in hosts_cfg.items():
        forbidden = {int(g) for g in cfg.get("forbidden_gpus", [])}
        for g in cfg.get("authorized_gpus", []):
            if int(g) not in forbidden:
                active_gpu_keys.add(f"{host}:{int(g)}")
        for g in cfg.get("watch_for_free_gpus", []):
            if int(g) not in forbidden:
                active_gpu_keys.add(f"{host}:{int(g)}")
    for stale_key in list(gpus_state):
        if stale_key not in active_gpu_keys:
            gpus_state.pop(stale_key, None)
    for stale_host in list(host_err_state):
        if stale_host not in hosts_cfg:
            host_err_state.pop(stale_host, None)

    for host, cfg in hosts_cfg.items():
        probe = host_probes.get(host, {})
        if probe.get("probe_error"):
            if not host_err_state.get(host):
                events.append({"type": "PROBE_ERROR", "host": host, "detail": probe["probe_error"]})
                host_err_state[host] = True
            continue
        host_err_state[host] = False

        forbidden = {int(g) for g in cfg.get("forbidden_gpus", [])}
        authorized = [int(g) for g in cfg.get("authorized_gpus", []) if int(g) not in forbidden]
        watch_free = [int(g) for g in cfg.get("watch_for_free_gpus", []) if int(g) not in forbidden]
        idle_util_pct = int(cfg.get("idle_util_pct", 5))
        idle_s = float(cfg.get("idle_s", default_idle_s))
        free_mem_mib = int(cfg.get("free_mem_mib", 1000))
        host_pending = int(cfg["pending_work"]) if "pending_work" in cfg else pending_work

        gpus = {str(k): v for k, v in (probe.get("gpus") or {}).items()}
        for idx in authorized:
            g = gpus.get(str(idx))
            if not g:
                continue
            key = f"{host}:{idx}"
            gs = gpus_state.setdefault(key, {"idle_since_ts": None, "idle_alerted": False, "free_alerted": False})
            util = g.get("util_pct")
            if util is not None and util < idle_util_pct:
                if gs.get("idle_since_ts") is None:
                    gs["idle_since_ts"] = now
                elapsed = now - float(gs["idle_since_ts"])
                alert_on_idle = bool(cfg.get("alert_on_idle", False))
                pids_count = int(g.get("pids_count", len(g.get("pids") or [])))
                mem_mib = g.get("mem_mib")
                effective_idle_s = (
                    max(600.0, idle_s)
                    if host_pending <= 0 and pids_count >= 1 and mem_mib is not None and mem_mib >= 500
                    else idle_s
                )
                if elapsed >= effective_idle_s and (host_pending > 0 or alert_on_idle) and not gs.get("idle_alerted"):
                    events.append({
                        "type": "GPU_IDLE_WITH_WORK" if host_pending > 0 else "IDLE_PAID_GPU",
                        "host": host,
                        "gpu": idx,
                        "util_pct": util,
                        "mem_mib": g.get("mem_mib"),
                        "idle_for_s": round(elapsed, 1),
                        "pending": host_pending,
                    })
                    gs["idle_alerted"] = True
            else:
                gs["idle_since_ts"] = None
                gs["idle_alerted"] = False

        for idx in watch_free:
            g = gpus.get(str(idx))
            if not g:
                continue
            key = f"{host}:{idx}"
            gs = gpus_state.setdefault(key, {"idle_since_ts": None, "idle_alerted": False, "free_alerted": False})
            pids_count = int(g.get("pids_count", len(g.get("pids") or [])))
            mem_mib = g.get("mem_mib")
            is_free = pids_count == 0 and mem_mib is not None and mem_mib < free_mem_mib
            if is_free:
                if not gs.get("free_alerted"):
                    events.append({
                        "type": "FREE_GPU_DETECTED",
                        "host": host,
                        "gpu": idx,
                        "mem_mib": mem_mib,
                        "util_pct": g.get("util_pct"),
                        "pids_count": pids_count,
                    })
                    gs["free_alerted"] = True
            else:
                gs["free_alerted"] = False

    return events


def _eval_logs(
    watch_logs: list[dict[str, Any]],
    log_probes: dict[str, dict[str, Any]],
    service_probes: dict[str, dict[str, Any]],
    default_stall_s: float,
    now: float,
    state: dict[str, Any],
) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    logs_state = state.setdefault("logs", {})
    for spec in watch_logs:
        name = str(spec["name"])
        lp = log_probes.get(name, {})
        mtime = lp.get("mtime")
        if mtime is None:
            continue

        svc_name = spec.get("service")
        if svc_name and not service_probes.get(svc_name, {}).get("is_active", False):
            continue
        if spec.get("pid") is not None and lp.get("pid_alive") is False:
            continue

        stall_s = float(spec.get("stall_s", default_stall_s))
        age_s = max(0.0, now - float(mtime))
        ls = logs_state.setdefault(name, {"stalled_mtime": None})
        if age_s > stall_s:
            if ls.get("stalled_mtime") != mtime:
                events.append({
                    "type": "JOB_STALLED",
                    "name": name,
                    "host": spec.get("host", "local"),
                    "path": lp.get("path", spec["path"]),
                    "age_s": round(age_s, 1),
                    "stall_s": stall_s,
                })
                ls["stalled_mtime"] = mtime
        else:
            ls["stalled_mtime"] = None
    return events


def _sanitize_host_snapshot(hosts_cfg: dict[str, dict[str, Any]], host_probes: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Strip forbidden GPUs from reported snapshots so watchdog never surfaces forbidden GPU state."""
    out: dict[str, Any] = {}
    for host, probe in host_probes.items():
        forbidden = {str(int(g)) for g in hosts_cfg.get(host, {}).get("forbidden_gpus", [])}
        gpus = {k: v for k, v in (probe.get("gpus") or {}).items() if str(k) not in forbidden}
        out[host] = {
            "probe_error": probe.get("probe_error"),
            "gpus": gpus,
            "forbidden_gpus_skipped": sorted(int(g) for g in forbidden),
        }
    return out


def poll_once(
    registry: dict[str, Any],
    state: dict[str, Any],
    *,
    stall_s: float = 600.0,
    idle_s: float = 600.0,
    heartbeat_s: float = 3600.0,
    now: float | None = None,
) -> dict[str, Any]:
    """Execute one full fleet probe and evaluate deterministic events against state."""
    ts_now = time.time() if now is None else float(now)
    services_cfg = normalize_services(registry.get("systemd_services"))
    hosts_cfg = normalize_hosts(registry.get("hosts"))
    watch_logs = [dict(x) for x in (registry.get("watch_logs") or []) if isinstance(x, dict) and x.get("name")]

    service_probes = {cfg["unit"]: probe_systemd_service(cfg["unit"]) for cfg in services_cfg}
    colab = probe_colab_pool(registry.get("colab_pool"))

    host_probes: dict[str, dict[str, Any]] = {}
    log_probes: dict[str, dict[str, Any]] = {}
    for host, hcfg in hosts_cfg.items():
        h_logs = [s for s in watch_logs if s.get("host", "local") == host]
        probe = probe_host(host, hcfg, h_logs)
        host_probes[host] = probe
        for s in h_logs:
            if s["name"] in (probe.get("logs") or {}):
                log_probes[s["name"]] = probe["logs"][s["name"]]

    for spec in watch_logs:
        if spec["name"] not in log_probes and spec.get("host", "local") == "local":
            log_probes[spec["name"]] = _probe_local_log(spec)

    pending_work = colab["pending"] if colab else int(registry.get("pending_work", 0))
    events: list[dict[str, Any]] = []
    events.extend(_eval_services(services_cfg, service_probes, state, colab=colab))
    events.extend(_eval_colab(colab, state))
    events.extend(_eval_hosts(hosts_cfg, host_probes, pending_work, idle_s, ts_now, state))
    events.extend(_eval_logs(watch_logs, log_probes, service_probes, stall_s, ts_now, state))

    last_hb = state.get("last_heartbeat_ts")
    if last_hb is None:
        state["last_heartbeat_ts"] = ts_now
        last_hb = ts_now

    trigger = "EVENT" if events else "POLL"
    if not events and heartbeat_s > 0 and (ts_now - float(last_hb)) >= heartbeat_s:
        elapsed = round(ts_now - float(last_hb), 1)
        events.append({"type": "HEARTBEAT", "elapsed_s": elapsed})
        state["last_heartbeat_ts"] = ts_now
        trigger = "HEARTBEAT"

    return {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts_now)),
        "trigger": trigger,
        "events": events,
        "services": service_probes,
        "hosts": _sanitize_host_snapshot(hosts_cfg, host_probes),
        "colab_pool": colab,
        "logs": log_probes,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--registry", type=Path, required=True, help="Path to fleet_registry.json")
    ap.add_argument("--poll-s", type=int, default=60, help="Poll interval seconds")
    ap.add_argument("--stall-s", type=float, default=600.0, help="Log mtime stall threshold seconds")
    ap.add_argument("--idle-s", type=float, default=600.0, help="Default GPU idle threshold seconds")
    ap.add_argument("--heartbeat-s", type=float, default=3600.0, help="Quiet heartbeat interval seconds (0 disables)")
    ap.add_argument("--state-file", type=Path, default=None, help="State file for delta/cooldown persistence")
    ap.add_argument("--once", action="store_true", help="Run a single probe and exit 0")
    args = ap.parse_args()

    state_file = args.state_file or args.registry.with_name(".fleet_watchdog_state.json")

    while True:
        registry = load_json_safe(args.registry, {})
        state = load_json_safe(state_file, {})
        snap = poll_once(
            registry,
            state,
            stall_s=args.stall_s,
            idle_s=args.idle_s,
            heartbeat_s=args.heartbeat_s,
        )
        atomic_write_json(state_file, state)
        if args.once or snap["events"]:
            if args.once and snap["trigger"] == "POLL":
                snap["trigger"] = "ONCE"
            print(json.dumps(snap, separators=(",", ":"), ensure_ascii=False), flush=True)
            return 0
        time.sleep(max(1, args.poll_s))


if __name__ == "__main__":
    raise SystemExit(main())
