#!/usr/bin/env python3
"""Global cost-aware, zero-setup cross-project GPU fleet queue dispatcher (it-ops).

Works for ANY project under ~/protein-design/<project> with ZERO per-project IT setup:
  - Auto-detects project from --project or CWD (~/protein-design/<project> or project_paths.json).
  - Schedules across all PI-exclusive GPUs: `work` A100, `cloud` 4x RTX 4090 (GPUs 0-3),
    and global Colab pool (`G4`/`A100`/`L4`, excluding `T4`/`H100`).
  - Efficiency-aware co-location (`SHARED_OK`): prefers completely idle (`FREE`) devices
    first; when none are free, co-locates onto partially used GPUs whenever VRAM fits
    with safety margin AND SM util <= coexist_max_util_pct (default 90%).
  - Colab L4 fallback for AF3/RFD4 when A100/G4 are unavailable (e.g. HTTP 503) and
    estimated_vram_mib fits L4 with safety margin (<= 20,990 MiB).
  - Cross-project fair-share scheduling (`active_running / weight, priority`).
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import fcntl
import glob
import json
import os
from pathlib import Path
import shlex
import signal
import subprocess
import sys
import tempfile
import threading
import time
from typing import Any

SKILL_DIR = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = SKILL_DIR / "config" / "fleet_config.json"
DEFAULT_QUEUE_DIR = Path.home() / ".gemini" / "state" / "gpu_queue"
DEFAULT_COLAB_QUEUE_DIR = Path.home() / ".gemini" / "state" / "colab_queue"
SSH_BASE = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10"]

REMOTE_GPU_PROBE_PY = r"""
import json, subprocess
gpus = {}
uuid_to_idx = {}
err = None
try:
    out = subprocess.check_output(
        ["nvidia-smi", "--query-gpu=index,uuid,utilization.gpu,memory.used,memory.free,memory.total", "--format=csv,noheader,nounits"],
        text=True,
        stderr=subprocess.PIPE,
    )
    for line in out.splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) == 6 and parts[0].isdigit():
            idx = int(parts[0])
            uuid_to_idx[parts[1]] = idx
            gpus[idx] = {
                "index": idx,
                "uuid": parts[1],
                "util_pct": int(parts[2]) if parts[2].isdigit() else None,
                "mem_used_mib": int(parts[3]) if parts[3].isdigit() else None,
                "mem_free_mib": int(parts[4]) if parts[4].isdigit() else None,
                "mem_total_mib": int(parts[5]) if parts[5].isdigit() else None,
                "pids": [],
                "pids_count": 0,
            }
except Exception as exc:
    err = str(exc)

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
                idx = uuid_to_idx[parts[0]]
                pid = int(parts[1]) if parts[1].isdigit() else parts[1]
                gpus[idx]["pids"].append(pid)
                gpus[idx]["pids_count"] = len(gpus[idx]["pids"])
    except subprocess.SubprocessError:
        pass

print(json.dumps({"gpus": gpus, "error": err}))
"""

_STOP_EVENT = threading.Event()
_wake_event = threading.Event()
_ACTIVE_PROCS_LOCK = threading.Lock()
_ACTIVE_PROCS: set[subprocess.Popen[str]] = set()


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_utc(ts: str | None) -> float | None:
    if not ts:
        return None
    try:
        return datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()
    except ValueError:
        return None


def detect_project_from_cwd(cwd: Path | None = None) -> str:
    """Auto-detect project name from CWD (~/protein-design/<project> or project_paths.json)."""
    cur = (cwd or Path.cwd()).resolve()
    for p in (cur, *cur.parents):
        pp = p / "project_paths.json"
        if pp.is_file():
            try:
                data = json.loads(pp.read_text(encoding="utf-8"))
                if isinstance(data, dict) and data.get("project"):
                    return str(data["project"]).strip()
            except (OSError, ValueError):
                pass
        if p.parent.name == "protein-design" and p.name not in ("scripts", "logs", "docs"):
            return p.name
    return cur.name or "default"


def atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2)
            fh.write("\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_name, path)
    finally:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)


def load_json_dict(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Expected JSON object in {path}, got {type(data).__name__}")
    return data


def load_merged_config(config_path: Path, overlay_paths: list[Path] | None = None) -> dict[str, Any]:
    """Load global fleet_config.json and merge any optional per-project overlays."""
    cfg = load_json_dict(config_path)
    overlays: list[Path] = []
    for raw in cfg.get("project_overlays") or []:
        overlays.append(Path(str(raw)))
    glob_pat = str(cfg.get("auto_discover_overlays_glob") or "").strip()
    if glob_pat:
        for match in sorted(glob.glob(glob_pat)):
            mp = Path(match)
            if mp not in overlays:
                overlays.append(mp)
    if overlay_paths:
        overlays.extend(overlay_paths)
    hosts = dict(cfg.get("hosts") or {})
    for ov_p in overlays:
        if not ov_p.is_file():
            continue
        try:
            ov = load_json_dict(ov_p)
        except (OSError, ValueError):
            continue
        for hname, hcfg in (ov.get("hosts") or {}).items():
            if not isinstance(hcfg, dict):
                continue
            merged_h = dict(hosts.get(hname) or {})
            merged_h.update(hcfg)
            merged_h.pop("forbidden_gpus", None)
            hosts[hname] = merged_h
    cfg["hosts"] = hosts
    return cfg


def ensure_queue_dirs(queue_dir: Path) -> dict[str, Path]:
    dirs = {name: queue_dir / name for name in ("pending", "running", "done", "failed", "locks")}
    for d in dirs.values():
        d.mkdir(parents=True, exist_ok=True)
    return dirs


def log_line(queue_dir: Path, msg: str) -> None:
    line = f"[{utc_now()}] {msg}"
    print(line, flush=True)
    try:
        queue_dir.mkdir(parents=True, exist_ok=True)
        with (queue_dir / "dispatcher.log").open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except OSError as exc:
        print(f"[{utc_now()}] WARNING: failed writing dispatcher.log: {exc}", file=sys.stderr, flush=True)


def build_ssh_cmd(host: str, host_cfg: dict[str, Any], remote_cmd: str) -> list[str]:
    if host == "local" or host_cfg.get("local"):
        return ["bash", "-lc", remote_cmd]
    target = str(host_cfg.get("ssh_target") or host)
    ssh_via = str(host_cfg.get("ssh_via") or "").strip()
    hops = [h.strip() for h in ssh_via.split("->") if h.strip()] if ssh_via else []
    hops.append(target)
    wrapped = remote_cmd
    for idx in range(len(hops) - 1, 0, -1):
        wrapped = f"ssh -o BatchMode=yes -o ConnectTimeout=10 {shlex.quote(hops[idx])} {shlex.quote(wrapped)}"
    return [*SSH_BASE, hops[0], wrapped]


def probe_host_gpus(host: str, host_cfg: dict[str, Any]) -> dict[str, Any]:
    remote_cmd = f"python3 -c {shlex.quote(REMOTE_GPU_PROBE_PY)}"
    cmd = build_ssh_cmd(host, host_cfg, remote_cmd)
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=25, check=False)
    except (OSError, subprocess.SubprocessError) as exc:
        return {"host": host, "error": str(exc), "gpus": {}}
    if res.returncode != 0:
        return {"host": host, "error": res.stderr.strip() or f"ssh rc={res.returncode}", "gpus": {}}
    lines = [ln for ln in res.stdout.splitlines() if ln.strip()]
    if not lines:
        return {"host": host, "error": "empty nvidia-smi probe output", "gpus": {}}
    try:
        parsed = json.loads(lines[-1])
    except json.JSONDecodeError as exc:
        return {"host": host, "error": f"invalid probe JSON: {exc}", "gpus": {}}
    gpus_norm = {int(k): v for k, v in (parsed.get("gpus") or {}).items()}
    return {"host": host, "error": parsed.get("error"), "gpus": gpus_norm}


def probe_colab_pool(cfg: dict[str, Any]) -> dict[str, Any]:
    cp = cfg.get("colab_pool") or {}
    if not cp or not cp.get("enabled", True):
        return {"enabled": False, "slots": []}
    sp = Path(str(cp.get("pool_status_path") or ""))
    ps: dict[str, Any] = {}
    if sp.is_file():
        try:
            ps = load_json_dict(sp)
        except (OSError, ValueError):
            ps = {}
    state_str = str(ps.get("state") or "").upper()
    stopped = state_str == "STOPPED_BY_PI"
    max_slots = int(cp.get("max_slots") or ps.get("max_slots") or 2)
    pending_q = int((ps.get("queue_counts") or {}).get("pending", ps.get("pending", 0)) or 0)
    running_q = int((ps.get("queue_counts") or {}).get("running", ps.get("running", 0)) or 0)
    active_slots = list(ps.get("active_slots") or [])
    forbidden_tiers = {str(t).upper() for t in (cp.get("forbidden_tiers") or ["T4", "H100"])}
    unavailable_tiers = {str(t).upper() for t in (ps.get("unavailable_tiers") or [])}
    tier_specs = cp.get("tier_specs") or {}
    return {
        "enabled": not stopped,
        "pool_state": state_str or "ACTIVE",
        "max_slots": max_slots,
        "pending_in_colab_queue": pending_q,
        "running_in_colab_queue": running_q,
        "active_slots": active_slots,
        "forbidden_tiers": sorted(forbidden_tiers),
        "unavailable_tiers": sorted(unavailable_tiers),
        "tier_specs": tier_specs,
    }


def _running_metadata(queue_dir: Path) -> tuple[dict[tuple[str, int], dict[str, Any]], dict[str, int], int]:
    running_dir = queue_dir / "running"
    claims: dict[tuple[str, int], dict[str, Any]] = {}
    by_proj: dict[str, int] = {}
    colab_handoffs = 0
    if not running_dir.is_dir():
        return claims, by_proj, colab_handoffs
    for jp in sorted(running_dir.glob("*.json")):
        try:
            rec = load_json_dict(jp)
        except (OSError, ValueError):
            continue
        proj = str(rec.get("project") or "default")
        by_proj[proj] = by_proj.get(proj, 0) + 1
        host = rec.get("claimed_host")
        gpu = rec.get("claimed_gpu")
        if host == "colab":
            colab_handoffs += 1
        elif host is not None and gpu is not None:
            claims[(str(host), int(gpu))] = rec
    return claims, by_proj, colab_handoffs


def evaluate_all_slots(
    cfg: dict[str, Any],
    probes: dict[str, dict[str, Any]],
    colab_probe: dict[str, Any],
    *,
    active_claims: dict[tuple[str, int], dict[str, Any]] | None = None,
    colab_handoffs: int = 0,
    now_ts: float | None = None,
) -> list[dict[str, Any]]:
    claims = active_claims or {}
    now = time.time() if now_ts is None else float(now_ts)
    slots: list[dict[str, Any]] = []
    hosts = cfg.get("hosts") or {}
    coexist_cfg = (cfg.get("placement") or {}).get("coexist") or {}
    coexist_global = bool(coexist_cfg.get("enabled", True))
    default_coexist_max_util = int(coexist_cfg.get("default_max_util_pct", 90))

    for host, hcfg in sorted(hosts.items()):
        if not isinstance(hcfg, dict):
            continue
        authorized = {int(g) for g in (hcfg.get("authorized_gpus") or [])}
        dev_class = str(hcfg.get("device_class") or "UNKNOWN")
        default_free_mib = int(hcfg.get("free_mem_mib") or 18000)
        idle_util_pct = int(hcfg.get("idle_util_pct") or 5)
        cfg_vram_total = int(hcfg.get("vram_total_mib") or 0)
        allow_coexist = coexist_global and bool(hcfg.get("allow_coexist", True))
        coexist_max_util = int(hcfg.get("coexist_max_util_pct") or default_coexist_max_util)
        coexist_margin_mib = int(hcfg.get("coexist_safety_margin_mib") or 1500)
        probe = probes.get(host, {})
        if probe.get("error"):
            slots.append({
                "kind": "host_gpu",
                "host": host,
                "gpu_id": None,
                "device_class": dev_class,
                "status": "PROBE_ERROR",
                "eligible": False,
                "is_shared": False,
                "reason": probe["error"],
            })
            continue
        for idx, ginfo in sorted((probe.get("gpus") or {}).items()):
            if authorized and idx not in authorized:
                slots.append({
                    "kind": "host_gpu",
                    "host": host,
                    "gpu_id": idx,
                    "device_class": dev_class,
                    "status": "UNREGISTERED",
                    "eligible": False,
                    "is_shared": False,
                    "reason": "not in authorized_gpus",
                })
                continue
            pids = list(ginfo.get("pids") or [])
            util = ginfo.get("util_pct")
            mem_free = ginfo.get("mem_free_mib")
            mem_used = ginfo.get("mem_used_mib")
            mem_total = int(ginfo.get("mem_total_mib") or cfg_vram_total)
            claim = claims.get((host, idx))
            est_rem_s = None
            if claim is not None:
                c_ts = parse_utc(claim.get("claimed_utc"))
                est_rt = float(claim.get("est_runtime_s") or 1800.0)
                if c_ts is not None:
                    est_rem_s = max(60.0, est_rt - max(0.0, now - c_ts))
            if claim is not None:
                slots.append({
                    "kind": "host_gpu",
                    "host": host,
                    "gpu_id": idx,
                    "device_class": dev_class,
                    "status": "CLAIMED",
                    "eligible": False,
                    "is_shared": True,
                    "util_pct": util,
                    "mem_used_mib": mem_used,
                    "mem_free_mib": mem_free,
                    "mem_total_mib": mem_total,
                    "default_min_free_mib": default_free_mib,
                    "pids": pids,
                    "est_remaining_s": est_rem_s,
                    "reason": "active dispatcher claim",
                })
                continue

            is_idle = (
                len(pids) == 0
                and util is not None
                and util <= idle_util_pct
                and mem_free is not None
                and mem_free >= default_free_mib
            )
            can_share = (
                not is_idle
                and allow_coexist
                and util is not None
                and util <= coexist_max_util
                and mem_free is not None
                and mem_free > coexist_margin_mib
            )
            if is_idle:
                status = "FREE"
                reason = "idle and >= free_mem_mib"
            elif can_share:
                status = "SHARED_OK"
                reason = f"co-locatable (pids={len(pids)} util={util}%<={coexist_max_util}% free={mem_free}MiB)"
            else:
                status = "BUSY"
                reason = f"saturated or low VRAM (pids={len(pids)} util={util}% free={mem_free}MiB)"

            slots.append({
                "kind": "host_gpu",
                "host": host,
                "gpu_id": idx,
                "device_class": dev_class,
                "status": status,
                "eligible": is_idle or can_share,
                "is_shared": not is_idle,
                "util_pct": util if util is not None else 0,
                "mem_used_mib": mem_used,
                "mem_free_mib": mem_free,
                "mem_total_mib": mem_total,
                "default_min_free_mib": default_free_mib,
                "coexist_safety_margin_mib": coexist_margin_mib,
                "coexist_max_util_pct": coexist_max_util,
                "pids": pids,
                "est_remaining_s": None if is_idle else est_rem_s,
                "reason": reason,
            })

    if colab_probe.get("enabled"):
        max_slots = int(colab_probe.get("max_slots") or 2)
        active_slots = list(colab_probe.get("active_slots") or [])
        pending_q = int(colab_probe.get("pending_in_colab_queue") or 0)
        busy_colab = max(len(active_slots), pending_q + int(colab_probe.get("running_in_colab_queue") or 0), colab_handoffs)
        idle_warm = [
            s for s in active_slots
            if isinstance(s, dict) and str(s.get("state") or "").upper() == "IDLE"
        ]
        free_capacity = max(len(idle_warm), max(0, max_slots - busy_colab))
        forbidden_tiers = set(colab_probe.get("forbidden_tiers") or ["T4", "H100"])
        unavailable_tiers = set(colab_probe.get("unavailable_tiers") or [])
        tier_specs = colab_probe.get("tier_specs") or {}
        for tier_name, tspec in tier_specs.items():
            t_up = str(tier_name).upper()
            if t_up in forbidden_tiers:
                continue
            tier_unavail = t_up in unavailable_tiers
            is_free = free_capacity > 0 and not tier_unavail
            if tier_unavail:
                status = "UNAVAILABLE"
                reason = f"colab tier {t_up} in cooldown (HTTP 503)"
            elif is_free:
                status = "FREE"
                reason = f"colab pool free_capacity={free_capacity}/{max_slots}"
            else:
                status = "BUSY"
                reason = f"colab pool at capacity ({busy_colab}/{max_slots})"
            slots.append({
                "kind": "colab_pool",
                "host": "colab",
                "gpu_id": f"colab:{t_up}",
                "colab_tier": t_up,
                "device_class": str(tspec.get("device_class") or f"COLAB_{t_up}"),
                "status": status,
                "eligible": is_free,
                "is_shared": False,
                "util_pct": 0 if is_free else 100,
                "mem_free_mib": int(tspec.get("vram_total_mib") or 0),
                "mem_total_mib": int(tspec.get("vram_total_mib") or 0),
                "safety_margin_mib": int(tspec.get("safety_margin_mib") or 1500),
                "default_min_free_mib": 0,
                "free_capacity": free_capacity if is_free else 0,
                "est_remaining_s": None if is_free else (300.0 if tier_unavail else 1200.0),
                "reason": reason,
            })
    return slots


def _pid_alive_local(pid: int) -> bool:
    if pid <= 1:
        return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def reconcile_stale_claims(
    queue_dir: Path,
    probes: dict[str, dict[str, Any]],
    *,
    dry_run: bool = False,
) -> list[dict[str, Any]]:
    dirs = ensure_queue_dirs(queue_dir)
    requeued: list[dict[str, Any]] = []
    lock_path = queue_dir / "queue.lock"
    with lock_path.open("a+", encoding="utf-8") as lf:
        fcntl.flock(lf.fileno(), fcntl.LOCK_EX)
        for jp in sorted(dirs["running"].glob("*.json")):
            rec = load_json_dict(jp)
            if rec.get("claimed_host") == "colab":
                continue
            disp_pid = rec.get("dispatcher_pid")
            if disp_pid is not None and _pid_alive_local(int(disp_pid)):
                continue
            host = rec.get("claimed_host")
            gpu_id = rec.get("claimed_gpu")
            gpu_pids: list[int] = []
            if host and gpu_id is not None and str(gpu_id).isdigit():
                ginfo = (probes.get(str(host), {}).get("gpus") or {}).get(int(gpu_id), {})
                gpu_pids = [int(p) for p in (ginfo.get("pids") or []) if str(p).isdigit()]
            if gpu_pids and rec.get("remote_child_pid") in gpu_pids:
                continue
            event = {
                "job_id": rec.get("job_id") or jp.stem,
                "file": jp.name,
                "claimed_host": host,
                "claimed_gpu": gpu_id,
                "dead_dispatcher_pid": disp_pid,
                "action": "WOULD_REQUEUE" if dry_run else "REQUEUED",
            }
            if not dry_run:
                rec["requeued_stale_claim"] = True
                rec["requeued_utc"] = utc_now()
                rec.pop("claimed_host", None)
                rec.pop("claimed_gpu", None)
                rec.pop("dispatcher_pid", None)
                rec.pop("claimed_utc", None)
                atomic_write_json(dirs["pending"] / jp.name, rec)
                jp.unlink(missing_ok=True)
                if host is not None and gpu_id is not None and str(gpu_id).isdigit():
                    (dirs["locks"] / f"{host}_gpu{int(gpu_id)}.json").unlink(missing_ok=True)
            requeued.append(event)
    return requeued


def _job_command_for_host(job: dict[str, Any], host: str) -> str | None:
    if host == "colab":
        if isinstance(job.get("colab_spec"), dict):
            return f"colab_handoff:{job['colab_spec'].get('task_type', 'task')}"
        return None
    by_host = job.get("command_by_host")
    if isinstance(by_host, dict):
        if host in by_host:
            return str(by_host[host])
        if "default" in by_host:
            return str(by_host["default"])
        return None
    cmd = job.get("command")
    return str(cmd) if cmd else None


def _slot_fits_job(cfg: dict[str, Any], job: dict[str, Any], slot: dict[str, Any]) -> tuple[bool, str, float]:
    host = str(slot["host"])
    if slot.get("status") in ("UNREGISTERED", "PROBE_ERROR"):
        return False, str(slot.get("reason") or slot["status"]), 0.0
    if _job_command_for_host(job, host) is None:
        return False, f"no command/colab_spec defined for host={host}", 0.0

    allowed_hosts = job.get("allowed_hosts")
    if allowed_hosts and host not in [str(h) for h in allowed_hosts]:
        return False, f"host {host} not in allowed_hosts {allowed_hosts}", 0.0

    if slot["kind"] == "host_gpu":
        gpu_id = int(slot["gpu_id"])
        allowed_gpus = job.get("allowed_gpus")
        if allowed_gpus is not None:
            if isinstance(allowed_gpus, dict):
                ha = allowed_gpus.get(host)
                if ha is not None and gpu_id not in [int(g) for g in ha]:
                    return False, f"gpu {gpu_id} not in allowed_gpus[{host}]", 0.0
            elif isinstance(allowed_gpus, list) and gpu_id not in [int(g) for g in allowed_gpus]:
                return False, f"gpu {gpu_id} not in allowed_gpus {allowed_gpus}", 0.0
    elif slot["kind"] == "colab_pool":
        tier = str(slot.get("colab_tier") or "").upper()
        allowed_tiers = job.get("allowed_colab_tiers")
        if allowed_tiers and tier not in [str(t).upper() for t in allowed_tiers]:
            return False, f"colab tier {tier} not in allowed_colab_tiers {allowed_tiers}", 0.0

    est_vram = int(job.get("estimated_vram_mib") or job.get("min_free_mib") or 0)
    mem_total = int(slot.get("mem_total_mib") or 0)
    if slot["kind"] == "colab_pool":
        margin = int(slot.get("safety_margin_mib") or 1500)
        if est_vram > 0 and mem_total > 0 and (est_vram + margin) > mem_total:
            return False, f"VRAM_REFUSED_COLAB: {est_vram}+{margin}={est_vram+margin} MiB > {slot.get('colab_tier')} {mem_total} MiB", 0.0
    elif est_vram > 0 and mem_total > 0 and mem_total < est_vram:
        return False, f"VRAM_REFUSED: total {mem_total} MiB < required {est_vram} MiB", 0.0

    if slot.get("eligible") and slot["kind"] == "host_gpu":
        mem_free = int(slot.get("mem_free_mib") or 0)
        if slot.get("is_shared"):
            if not bool(job.get("allow_coexist", True)):
                return False, "job disallows co-location (allow_coexist=false)", 0.0
            margin = int(job.get("coexist_safety_margin_mib") or slot.get("coexist_safety_margin_mib") or 1500)
            req_free = est_vram + margin
            if mem_free < req_free:
                return False, f"VRAM_REFUSED_COEXIST: free {mem_free} MiB < required {est_vram}+{margin}={req_free} MiB", 0.0
        else:
            req_free = est_vram if est_vram > 0 else int(slot.get("default_min_free_mib") or 0)
            if mem_free < req_free:
                return False, f"VRAM_REFUSED: free {mem_free} MiB < required {req_free} MiB", 0.0

    jtype = str(job.get("job_type") or "default").lower()
    placement_cfg = cfg.get("placement") or {}
    aff_table = placement_cfg.get("affinity") or {}
    type_map = aff_table.get(jtype) or aff_table.get("default") or {}
    dev_class = str(slot.get("device_class") or "")
    base_tp = float(type_map.get(dev_class, 0.0))
    if base_tp <= 0.0:
        return False, f"device_class {dev_class} not enabled for job_type={jtype}", 0.0

    if slot.get("status") == "SHARED_OK":
        coexist_cfg = placement_cfg.get("coexist") or {}
        tp_factors = coexist_cfg.get("throughput_factor_by_type") or {}
        factor = float(tp_factors.get(jtype, tp_factors.get("default", 0.55)))
        util_pct = float(slot.get("util_pct") or 0.0)
        headroom_scale = max(0.25, 1.0 - (util_pct / 200.0))
        eff_tp = base_tp * factor * headroom_scale
        return True, "fits_shared", eff_tp
    return True, "fits", base_tp


def choose_placement(
    cfg: dict[str, Any],
    job: dict[str, Any],
    all_slots: list[dict[str, Any]],
) -> tuple[dict[str, Any] | None, str, list[str]]:
    placement_cfg = cfg.get("placement") or {}
    default_busy_wait_s = float(placement_cfg.get("default_busy_wait_s") or 1800.0)
    job_base_s = float(job.get("est_runtime_s") or placement_cfg.get("default_job_runtime_s") or 900.0)
    prefer_idle_first = bool((placement_cfg.get("coexist") or {}).get("prefer_idle_first", True))

    fitting_all: list[tuple[float, dict[str, Any]]] = []
    idle_free: list[tuple[float, dict[str, Any]]] = []
    shared_free: list[tuple[float, dict[str, Any]]] = []
    rejects: list[str] = []

    for slot in all_slots:
        ok, reason, eff_tp = _slot_fits_job(cfg, job, slot)
        if not ok:
            rejects.append(f"{slot.get('host')}:{slot.get('gpu_id')}: {reason}")
            continue
        fitting_all.append((eff_tp, slot))
        if slot.get("eligible"):
            if slot.get("is_shared"):
                shared_free.append((eff_tp, slot))
            else:
                idle_free.append((eff_tp, slot))

    if not fitting_all:
        return None, "NO_FITTING_DEVICE", rejects
    if not idle_free and not shared_free:
        return None, "ALL_FITTING_BUSY", rejects

    best_overall_tp = max(tp for tp, _ in fitting_all)

    if idle_free or not prefer_idle_first:
        pool = idle_free if idle_free else shared_free
        pool.sort(key=lambda pair: (-pair[0], str(pair[1]["host"]), str(pair[1]["gpu_id"])))
        best_tp, best_slot = pool[0]
        if best_tp >= best_overall_tp - 1e-9:
            return best_slot, f"BEST_THROUGHPUT_FREE (tp={best_tp:.2f}, class={best_slot['device_class']})", rejects
        busy_fastest = [s for tp, s in fitting_all if tp >= best_overall_tp - 1e-9 and (not s.get("eligible") or s.get("is_shared"))]
        if not busy_fastest:
            return best_slot, f"BEST_THROUGHPUT_FREE (tp={best_tp:.2f}, class={best_slot['device_class']})", rejects
        wait_s = min(
            float(s.get("est_remaining_s") if s.get("est_remaining_s") is not None else default_busy_wait_s)
            for s in busy_fastest
        )
        time_on_best = wait_s + (job_base_s / best_overall_tp)
        time_on_slower = job_base_s / best_tp
        if bool(job.get("allow_backfill", True)) and time_on_slower <= time_on_best:
            return (
                best_slot,
                f"BACKFILL_SLOWER_FREE (slower={time_on_slower:.0f}s <= wait+best={time_on_best:.0f}s, class={best_slot['device_class']})",
                rejects,
            )
        return (
            None,
            f"WAIT_FOR_FASTER_DEVICE (wait+best={time_on_best:.0f}s < slower={time_on_slower:.0f}s)",
            rejects,
        )

    shared_free.sort(
        key=lambda pair: (
            -int(pair[1].get("mem_free_mib") or 0),
            int(pair[1].get("util_pct") or 0),
            -pair[0],
            str(pair[1]["host"]),
            str(pair[1]["gpu_id"]),
        )
    )
    best_tp, best_shared = shared_free[0]
    busy_fastest = [s for tp, s in fitting_all if tp >= best_overall_tp - 1e-9 and not s.get("eligible")]
    if not busy_fastest:
        return (
            best_shared,
            f"COLOCATE_SHARED_GPU (free={best_shared.get('mem_free_mib')}MiB, util={best_shared.get('util_pct')}%, eff_tp={best_tp:.2f})",
            rejects,
        )
    wait_s = min(
        float(s.get("est_remaining_s") if s.get("est_remaining_s") is not None else default_busy_wait_s)
        for s in busy_fastest
    )
    time_on_best = wait_s + (job_base_s / best_overall_tp)
    time_on_shared = job_base_s / best_tp
    if bool(job.get("allow_backfill", True)) and time_on_shared <= time_on_best:
        return (
            best_shared,
            f"COLOCATE_SHARED_GPU (free={best_shared.get('mem_free_mib')}MiB, util={best_shared.get('util_pct')}%, shared={time_on_shared:.0f}s <= wait+best={time_on_best:.0f}s)",
            rejects,
        )
    return (
        None,
        f"WAIT_FOR_FASTER_DEVICE (wait+best={time_on_best:.0f}s < shared={time_on_shared:.0f}s)",
        rejects,
    )


def sort_pending_fair_share(
    cfg: dict[str, Any],
    pending_items: list[tuple[Path, dict[str, Any]]],
    active_by_project: dict[str, int],
) -> list[tuple[Path, dict[str, Any]]]:
    fs_cfg = cfg.get("fair_share") or {}
    default_w = float(fs_cfg.get("default_weight") or 1.0)
    weights = fs_cfg.get("project_weights") or {}

    def _key(pair: tuple[Path, dict[str, Any]]) -> tuple[float, int, str, str]:
        jp, job = pair
        proj = str(job.get("project") or "default")
        w = max(0.01, float(weights.get(proj, default_w)))
        active = int(active_by_project.get(proj, 0))
        return (active / w, int(job.get("priority", 100)), str(job.get("created_utc") or ""), jp.name)

    return sorted(pending_items, key=_key)


def _load_pending_jobs(pending_dir: Path) -> list[tuple[Path, dict[str, Any]]]:
    items: list[tuple[Path, dict[str, Any]]] = []
    if not pending_dir.is_dir():
        return items
    for jp in sorted(pending_dir.glob("*.json")):
        if jp.name.startswith("."):
            continue
        items.append((jp, load_json_dict(jp)))
    return items


def _consume_slot_for_plan(slots: list[dict[str, Any]], chosen: dict[str, Any]) -> None:
    if chosen["kind"] == "host_gpu":
        chosen["eligible"] = False
        chosen["status"] = "CLAIMED"
        return
    new_cap = max(0, int(chosen.get("free_capacity") or 1) - 1)
    for s in slots:
        if s.get("kind") == "colab_pool":
            s["free_capacity"] = new_cap
            if new_cap <= 0:
                s["eligible"] = False
                s["status"] = "BUSY"


def plan_assignments(
    cfg: dict[str, Any],
    queue_dir: Path,
    probes: dict[str, dict[str, Any]],
    colab_probe: dict[str, Any],
    *,
    now_ts: float | None = None,
) -> dict[str, Any]:
    stale = reconcile_stale_claims(queue_dir, probes, dry_run=True)
    active_claims, active_by_proj, colab_handoffs = _running_metadata(queue_dir)
    slots = evaluate_all_slots(
        cfg,
        probes,
        colab_probe,
        active_claims=active_claims,
        colab_handoffs=colab_handoffs,
        now_ts=now_ts,
    )
    pending = _load_pending_jobs(queue_dir / "pending")
    ordered = sort_pending_fair_share(cfg, pending, active_by_proj)
    sim_active = dict(active_by_proj)

    assignments: list[dict[str, Any]] = []
    deferred: list[dict[str, Any]] = []
    remaining = list(ordered)
    while remaining:
        remaining = sort_pending_fair_share(cfg, remaining, sim_active)
        jp, job = remaining.pop(0)
        jid = str(job.get("job_id") or jp.stem)
        proj = str(job.get("project") or "default")
        chosen, decision_reason, rejects = choose_placement(cfg, job, slots)
        if chosen is not None:
            cmd = _job_command_for_host(job, str(chosen["host"])) or ""
            if chosen["kind"] == "host_gpu":
                cmd = cmd.format(gpu_id=chosen["gpu_id"], host=chosen["host"])
            assignments.append({
                "job_id": jid,
                "project": proj,
                "job_type": job.get("job_type", "default"),
                "estimated_vram_mib": job.get("estimated_vram_mib", 0),
                "host": chosen["host"],
                "gpu_id": chosen["gpu_id"],
                "device_class": chosen["device_class"],
                "shared_gpu": bool(chosen.get("is_shared", False)),
                "placement_reason": decision_reason,
                "command": cmd,
            })
            _consume_slot_for_plan(slots, chosen)
            sim_active[proj] = sim_active.get(proj, 0) + 1
        else:
            deferred.append({
                "job_id": jid,
                "project": proj,
                "job_type": job.get("job_type", "default"),
                "estimated_vram_mib": job.get("estimated_vram_mib", 0),
                "reason": decision_reason,
                "rejects": rejects,
            })

    return {
        "timestamp": utc_now(),
        "stale_claims": stale,
        "slots": slots,
        "pending_count": len(pending),
        "would_launch": assignments,
        "deferred_pending": deferred,
    }


def _work_dir_for_host(job: dict[str, Any], host: str) -> str:
    by_host = job.get("work_dir_by_host")
    if isinstance(by_host, dict):
        if host in by_host:
            return str(by_host[host]).strip()
        if "default" in by_host:
            return str(by_host["default"]).strip()
    return str(job.get("work_dir") or "").strip()


def _verify_remote_preflight(host: str, host_cfg: dict[str, Any], job: dict[str, Any]) -> None:
    require_optd = bool(job.get("require_option_d", False))
    optd_path = str(job.get("option_d_path") or "").strip()
    if isinstance(job.get("option_d_by_host"), dict) and host in job["option_d_by_host"]:
        optd_path = str(job["option_d_by_host"][host]).strip()
    if require_optd and not optd_path:
        wdir = _work_dir_for_host(job, host)
        if not wdir:
            raise FileNotFoundError(f"Job {job.get('job_id')} missing option_d_path/work_dir for OPTION_D_ACCEPTED")
        optd_path = str(Path(wdir) / "OPTION_D_ACCEPTED")

    exp_sha = str(job.get("gates_sha256") or "").strip()
    gates_yaml = str(job.get("gates_yaml_path") or "").strip()
    need_sha = bool(exp_sha and gates_yaml and host != "colab")

    if not require_optd and not need_sha:
        return

    parts: list[str] = []
    if require_optd:
        parts.append(f"if test -s {shlex.quote(optd_path)}; then echo OPTD=OK; else echo OPTD=MISSING; fi")
    if need_sha:
        parts.append(f"echo SHA=$(sha256sum {shlex.quote(gates_yaml)} 2>/dev/null | cut -d' ' -f1)")
    combined_cmd = "; ".join(parts)
    res = subprocess.run(build_ssh_cmd(host, host_cfg, combined_cmd), capture_output=True, text=True, timeout=20, check=False)
    kv: dict[str, str] = {}
    for line in res.stdout.splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            kv[k.strip()] = v.strip()

    if require_optd:
        if res.returncode != 0 or kv.get("OPTD") != "OK":
            raise FileNotFoundError(f"Fail-closed: missing/empty OPTION_D_ACCEPTED on {host}: {optd_path}")
    if need_sha:
        actual_sha = kv.get("SHA", "")
        if res.returncode != 0 or not actual_sha.startswith(exp_sha):
            raise RuntimeError(f"Fail-closed: gates SHA mismatch on {host}: expected {exp_sha}, got {actual_sha}")


def _colab_queue_dir(cfg: dict[str, Any]) -> Path:
    cp = cfg.get("colab_pool") or {}
    return Path(str(cp.get("queue_dir") or DEFAULT_COLAB_QUEUE_DIR))


def _handoff_to_colab(
    cfg: dict[str, Any],
    queue_dir: Path,
    running_path: Path,
    job: dict[str, Any],
    chosen: dict[str, Any],
) -> None:
    cp = cfg.get("colab_pool") or {}
    work_host = str(cp.get("work_host") or "work")
    work_cfg = (cfg.get("hosts") or {}).get(work_host, {"ssh_target": work_host})
    if bool(job.get("require_option_d", False)):
        _verify_remote_preflight(work_host, work_cfg, job)

    cq_dir = _colab_queue_dir(cfg)
    for sub in ("pending", "running", "done", "failed"):
        (cq_dir / sub).mkdir(parents=True, exist_ok=True)

    colab_spec = dict(job.get("colab_spec") or {})
    tid = str(colab_spec.get("task_id") or job.get("job_id") or running_path.stem)
    colab_spec["task_id"] = tid
    colab_spec.setdefault("project", str(job.get("project") or "default"))
    colab_spec.setdefault("estimated_vram_mib", int(job.get("estimated_vram_mib") or 0))
    colab_spec.setdefault("created_utc", utc_now())
    colab_spec.setdefault("priority", int(job.get("priority", 50)))
    colab_spec["preferred_colab_tier"] = chosen.get("colab_tier")

    lock_p = cq_dir / "colab_queue.lock"
    with lock_p.open("a+", encoding="utf-8") as lf:
        fcntl.flock(lf.fileno(), fcntl.LOCK_EX)
        dst = cq_dir / "pending" / f"{tid}.json"
        if not any((cq_dir / s / f"{tid}.json").exists() for s in ("pending", "running", "done", "failed")):
            atomic_write_json(dst, colab_spec)

    job["colab_task_id"] = tid
    job["colab_queue_file"] = str(cq_dir / "pending" / f"{tid}.json")
    atomic_write_json(running_path, job)
    log_line(queue_dir, f"HANDOFF_COLAB job={job.get('job_id')} proj={job.get('project')} tier={chosen.get('colab_tier')} task={tid}")


def sync_colab_handoffs(cfg: dict[str, Any], queue_dir: Path) -> list[dict[str, Any]]:
    dirs = ensure_queue_dirs(queue_dir)
    cq_dir = _colab_queue_dir(cfg)
    finalized: list[dict[str, Any]] = []
    for jp in sorted(dirs["running"].glob("*.json")):
        rec = load_json_dict(jp)
        if rec.get("claimed_host") != "colab" or not rec.get("colab_task_id"):
            continue
        tid = str(rec["colab_task_id"])
        for state in ("done", "failed"):
            p = cq_dir / state / f"{tid}.json"
            if p.is_file():
                rec["status"] = state
                rec["finished_utc"] = utc_now()
                rec["colab_result"] = load_json_dict(p)
                atomic_write_json(dirs[state] / jp.name, rec)
                jp.unlink(missing_ok=True)
                log_line(queue_dir, f"COLAB_{state.upper()} job={rec.get('job_id')} colab_task={tid}")
                finalized.append({"job_id": rec.get("job_id"), "state": state})
                break
    return finalized


def _kill_pg(proc: subprocess.Popen[str]) -> None:
    try:
        pgid = os.getpgid(proc.pid)
    except ProcessLookupError:
        return
    for sig, wait_s in ((signal.SIGTERM, 2.0), (signal.SIGKILL, 0.5)):
        try:
            os.killpg(pgid, sig)
        except ProcessLookupError:
            return
        time.sleep(wait_s)


def _execute_host_job(
    cfg: dict[str, Any],
    queue_dir: Path,
    running_path: Path,
    job: dict[str, Any],
    host: str,
    gpu_id: int,
) -> None:
    dirs = ensure_queue_dirs(queue_dir)
    jid = str(job.get("job_id") or running_path.stem)
    host_cfg = (cfg.get("hosts") or {}).get(host, {})
    slot_lock_meta = dirs["locks"] / f"{host}_gpu{gpu_id}.json"
    t0 = time.time()
    proc: subprocess.Popen[str] | None = None
    try:
        _verify_remote_preflight(host, host_cfg, job)
        raw_cmd = _job_command_for_host(job, host)
        if not raw_cmd:
            raise RuntimeError(f"No command for host={host}")
        cmd_str = raw_cmd.format(gpu_id=gpu_id, host=host)
        work_dir = _work_dir_for_host(job, host)
        env_prefix = f"export CUDA_VISIBLE_DEVICES={gpu_id}; "
        if work_dir:
            env_prefix += f"cd {shlex.quote(work_dir)} && "
        full_remote = f"bash -lc {shlex.quote(env_prefix + cmd_str)}"
        exec_cmd = build_ssh_cmd(host, host_cfg, full_remote)
        log_file = queue_dir / f"{jid}_{host}_gpu{gpu_id}.log"
        timeout_s = int(job["timeout_s"]) if job.get("timeout_s") else None

        log_line(queue_dir, f"LAUNCH job={jid} proj={job.get('project','default')} on {host}:gpu{gpu_id} (shared={job.get('shared_gpu', False)}) -> {log_file}")
        with log_file.open("w", encoding="utf-8") as lf:
            proc = subprocess.Popen(
                exec_cmd,
                stdout=lf,
                stderr=subprocess.STDOUT,
                text=True,
                start_new_session=True,
            )
            with _ACTIVE_PROCS_LOCK:
                _ACTIVE_PROCS.add(proc)
            rc = proc.wait(timeout=timeout_s)
        elapsed = round(time.time() - t0, 1)
        job["finished_utc"] = utc_now()
        job["elapsed_s"] = elapsed
        job["rc"] = rc
        job["log_file"] = str(log_file)
        dst_dir = dirs["done"] if rc == 0 else dirs["failed"]
        job["status"] = "done" if rc == 0 else "failed"
        atomic_write_json(dst_dir / running_path.name, job)
        running_path.unlink(missing_ok=True)
        log_line(queue_dir, f"{'DONE' if rc == 0 else 'FAILED'} job={jid} on {host}:gpu{gpu_id} rc={rc} elapsed={elapsed}s")
    except subprocess.TimeoutExpired:
        if proc is not None:
            _kill_pg(proc)
        job["finished_utc"] = utc_now()
        job["elapsed_s"] = round(time.time() - t0, 1)
        job["status"] = "failed"
        job["error"] = "timeout"
        atomic_write_json(dirs["failed"] / running_path.name, job)
        running_path.unlink(missing_ok=True)
        log_line(queue_dir, f"TIMEOUT job={jid} on {host}:gpu{gpu_id}")
    except Exception as exc:
        if proc is not None and proc.poll() is None:
            _kill_pg(proc)
        job["finished_utc"] = utc_now()
        job["elapsed_s"] = round(time.time() - t0, 1)
        job["status"] = "failed"
        job["error"] = str(exc)
        atomic_write_json(dirs["failed"] / running_path.name, job)
        running_path.unlink(missing_ok=True)
        log_line(queue_dir, f"ERROR job={jid} on {host}:gpu{gpu_id}: {exc}")
    finally:
        if proc is not None:
            with _ACTIVE_PROCS_LOCK:
                _ACTIVE_PROCS.discard(proc)
        slot_lock_meta.unlink(missing_ok=True)
        _wake_event.set()


def dispatch_tick(
    cfg: dict[str, Any],
    queue_dir: Path,
    *,
    dry_run: bool = False,
    wait_workers: bool = True,
) -> dict[str, Any]:
    dirs = ensure_queue_dirs(queue_dir)
    hosts_cfg = cfg.get("hosts") or {}
    probes = {h: probe_host_gpus(h, c) for h, c in hosts_cfg.items() if isinstance(c, dict)}
    colab_probe = probe_colab_pool(cfg)

    if dry_run:
        return plan_assignments(cfg, queue_dir, probes, colab_probe)

    requeued = reconcile_stale_claims(queue_dir, probes, dry_run=False)
    for ev in requeued:
        log_line(queue_dir, f"REQUEUED stale claim {ev['job_id']} from {ev['claimed_host']}:gpu{ev['claimed_gpu']}")
    sync_colab_handoffs(cfg, queue_dir)

    launched: list[dict[str, Any]] = []
    threads: list[threading.Thread] = []
    lock_path = queue_dir / "queue.lock"
    with lock_path.open("a+", encoding="utf-8") as lf:
        fcntl.flock(lf.fileno(), fcntl.LOCK_EX)
        active_claims, active_by_proj, colab_handoffs = _running_metadata(queue_dir)
        slots = evaluate_all_slots(
            cfg,
            probes,
            colab_probe,
            active_claims=active_claims,
            colab_handoffs=colab_handoffs,
        )
        pending = _load_pending_jobs(dirs["pending"])
        remaining = list(pending)
        sim_active = dict(active_by_proj)
        while remaining:
            remaining = sort_pending_fair_share(cfg, remaining, sim_active)
            jp, job = remaining.pop(0)
            chosen, decision_reason, _ = choose_placement(cfg, job, slots)
            if chosen is None:
                continue
            host = str(chosen["host"])
            jid = str(job.get("job_id") or jp.stem)
            proj = str(job.get("project") or "default")
            job["claimed_host"] = host
            job["claimed_gpu"] = chosen["gpu_id"]
            job["claimed_device_class"] = chosen["device_class"]
            job["shared_gpu"] = bool(chosen.get("is_shared", False))
            job["placement_reason"] = decision_reason
            job["claimed_utc"] = utc_now()
            job["dispatcher_pid"] = os.getpid()
            job["status"] = "running"
            running_path = dirs["running"] / jp.name
            atomic_write_json(running_path, job)
            jp.unlink(missing_ok=True)
            _consume_slot_for_plan(slots, chosen)
            sim_active[proj] = sim_active.get(proj, 0) + 1

            if chosen["kind"] == "colab_pool":
                try:
                    _handoff_to_colab(cfg, queue_dir, running_path, job, chosen)
                    launched.append({"job_id": jid, "project": proj, "host": "colab", "gpu_id": chosen["gpu_id"], "reason": decision_reason})
                except Exception as exc:
                    job["status"] = "failed"
                    job["error"] = str(exc)
                    atomic_write_json(dirs["failed"] / jp.name, job)
                    running_path.unlink(missing_ok=True)
                    log_line(queue_dir, f"COLAB_HANDOFF_ERROR job={jid}: {exc}")
            else:
                gpu_id = int(chosen["gpu_id"])
                atomic_write_json(dirs["locks"] / f"{host}_gpu{gpu_id}.json", {
                    "job_id": jid,
                    "project": proj,
                    "host": host,
                    "gpu_id": gpu_id,
                    "shared_gpu": bool(chosen.get("is_shared", False)),
                    "dispatcher_pid": os.getpid(),
                    "claimed_utc": job["claimed_utc"],
                })
                t = threading.Thread(
                    target=_execute_host_job,
                    args=(cfg, queue_dir, running_path, job, host, gpu_id),
                    name=f"gpu-{host}-{gpu_id}-{jid}",
                    daemon=False,
                )
                t.start()
                threads.append(t)
                launched.append({"job_id": jid, "project": proj, "host": host, "gpu_id": gpu_id, "shared_gpu": bool(chosen.get("is_shared", False)), "reason": decision_reason})

    if wait_workers:
        for t in threads:
            t.join()

    return {
        "timestamp": utc_now(),
        "requeued": requeued,
        "launched": launched,
    }


def enqueue_job(queue_dir: Path, job: dict[str, Any], *, overwrite: bool = False) -> Path:
    dirs = ensure_queue_dirs(queue_dir)
    jid = str(job["job_id"]).strip()
    if not jid:
        raise ValueError("job_id must be non-empty")
    if not (job.get("command") or job.get("command_by_host") or job.get("colab_spec")):
        raise ValueError("Job must define command, command_by_host, or colab_spec")
    lock_path = queue_dir / "queue.lock"
    with lock_path.open("a+", encoding="utf-8") as lf:
        fcntl.flock(lf.fileno(), fcntl.LOCK_EX)
        for sub in ("pending", "running", "done", "failed"):
            candidate = dirs[sub] / f"{jid}.json"
            if candidate.exists():
                if overwrite and sub == "pending":
                    continue
                raise FileExistsError(f"Job {jid} already exists in {sub}/ ({candidate})")
        payload = dict(job)
        payload["job_id"] = jid
        proj = str(payload.get("project") or "").strip()
        if not proj or proj == "auto":
            proj = detect_project_from_cwd()
        payload["project"] = proj
        payload.setdefault("job_type", "default")
        payload.setdefault("estimated_vram_mib", 0)
        payload.setdefault("priority", 100)
        payload.setdefault("require_option_d", False)
        payload.setdefault("created_utc", utc_now())
        payload["status"] = "pending"
        dst = dirs["pending"] / f"{jid}.json"
        atomic_write_json(dst, payload)
        return dst


def run_daemon(config_path: Path, queue_dir: Path, poll_s: int = 20) -> int:
    def _handle_sig(signum: int, _frame: Any) -> None:
        log_line(queue_dir, f"Signal {signum} received; stopping global GPU dispatcher...")
        _STOP_EVENT.set()
        _wake_event.set()
        with _ACTIVE_PROCS_LOCK:
            procs = list(_ACTIVE_PROCS)
        for p in procs:
            if p.poll() is None:
                _kill_pg(p)

    signal.signal(signal.SIGTERM, _handle_sig)
    signal.signal(signal.SIGINT, _handle_sig)
    log_line(queue_dir, f"Global GPU fleet dispatcher starting (config={config_path}, queue={queue_dir}, poll_s={poll_s})")
    while not _STOP_EVENT.is_set():
        try:
            cfg = load_merged_config(config_path)
            dispatch_tick(cfg, queue_dir, dry_run=False, wait_workers=False)
        except Exception as exc:
            log_line(queue_dir, f"DISPATCH_ERROR: {exc}")
        if not _STOP_EVENT.is_set():
            _wake_event.wait(timeout=max(5, poll_s))
            _wake_event.clear()
    log_line(queue_dir, "Global GPU fleet dispatcher exited.")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    ap.add_argument("--queue-dir", type=Path, default=None)
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("probe", help="Probe live GPUs across all hosts + Colab pool")
    sub.add_parser("dry-run", help="Show cost-aware placement plan without launching")
    sub.add_parser("reconcile", help="Clean up stale locks / dead-PID running claims")
    p_tick = sub.add_parser("tick", help="Run one dispatch cycle")
    p_tick.add_argument("--dry-run", action="store_true")
    p_dm = sub.add_parser("daemon", help="Run continuous global GPU dispatcher daemon")
    p_dm.add_argument("--poll-s", type=int, default=20)
    p_enq = sub.add_parser("enqueue", help="Enqueue a job into the shared global queue")
    p_enq.add_argument("--spec-json", type=Path, default=None)
    p_enq.add_argument("--project", default="auto", help="Project name (default: auto-detect from CWD)")
    p_enq.add_argument("--job-id", default=None)
    p_enq.add_argument("--job-type", default="default")
    p_enq.add_argument("--vram-mib", type=int, default=0)
    p_enq.add_argument("--priority", type=int, default=100)
    p_enq.add_argument("--est-runtime-s", type=int, default=900)
    p_enq.add_argument("--work-dir", default="")
    p_enq.add_argument("--command", default="")
    p_enq.add_argument("--require-option-d", action="store_true")
    p_enq.add_argument("--no-require-option-d", action="store_true")
    p_enq.add_argument("--overwrite", action="store_true")

    args = ap.parse_args()
    cfg = load_merged_config(args.config)
    queue_dir = args.queue_dir or Path(str(cfg.get("queue_dir") or DEFAULT_QUEUE_DIR))

    if args.cmd == "probe":
        hosts_cfg = cfg.get("hosts") or {}
        probes = {h: probe_host_gpus(h, c) for h, c in hosts_cfg.items() if isinstance(c, dict)}
        cp = probe_colab_pool(cfg)
        active_claims, active_by_proj, colab_handoffs = _running_metadata(queue_dir)
        slots = evaluate_all_slots(cfg, probes, cp, active_claims=active_claims, colab_handoffs=colab_handoffs)
        print(json.dumps({"timestamp": utc_now(), "active_by_project": active_by_proj, "colab_pool": cp, "slots": slots}, indent=2))
        return 0
    if args.cmd == "dry-run":
        res = dispatch_tick(cfg, queue_dir, dry_run=True)
        print(json.dumps(res, indent=2))
        return 0
    if args.cmd == "reconcile":
        hosts_cfg = cfg.get("hosts") or {}
        probes = {h: probe_host_gpus(h, c) for h, c in hosts_cfg.items() if isinstance(c, dict)}
        print(json.dumps({"timestamp": utc_now(), "requeued": reconcile_stale_claims(queue_dir, probes, dry_run=False)}, indent=2))
        return 0
    if args.cmd == "tick":
        res = dispatch_tick(cfg, queue_dir, dry_run=bool(args.dry_run), wait_workers=True)
        print(json.dumps(res, indent=2))
        return 0
    if args.cmd == "daemon":
        return run_daemon(args.config, queue_dir, poll_s=args.poll_s)
    if args.cmd == "enqueue":
        if args.spec_json is not None:
            spec = load_json_dict(args.spec_json)
        else:
            if not args.job_id or not args.command:
                raise SystemExit("enqueue requires --spec-json OR (--job-id AND --command)")
            proj = detect_project_from_cwd() if (not args.project or args.project == "auto") else args.project
            req_optd = bool(args.require_option_d) and not bool(args.no_require_option_d)
            spec = {
                "job_id": args.job_id,
                "project": proj,
                "job_type": args.job_type,
                "estimated_vram_mib": args.vram_mib,
                "priority": args.priority,
                "est_runtime_s": args.est_runtime_s,
                "work_dir": args.work_dir or str(Path.cwd()),
                "command": args.command,
                "require_option_d": req_optd,
            }
        dst = enqueue_job(queue_dir, spec, overwrite=bool(args.overwrite))
        print(json.dumps({"enqueued": str(dst)}, indent=2))
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
