#!/usr/bin/env python3
"""Global persistent systemd wrapper for fleet_watchdog.py.

Works with ZERO per-project configuration. Dynamically discovers any optional
project overlays matching fleet_config.json `auto_discover_overlays_glob`,
merges them with global defaults, runs fleet_watchdog.py, and mirrors state.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import glob
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from typing import Any

SKILL_DIR = Path(__file__).resolve().parents[1]
WATCHDOG_SCRIPT = SKILL_DIR / "scripts" / "fleet_watchdog.py"
DEFAULT_CONFIG = SKILL_DIR / "config" / "fleet_config.json"
DEFAULT_STATE_DIR = Path.home() / ".gemini" / "state"

_STOP = False
_CHILD: subprocess.Popen[str] | None = None


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _atomic_write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2)
            fh.write("\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_name, path)
    finally:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)


def build_merged_registry(config_path: Path, out_registry: Path) -> list[Path]:
    """Merge global fleet_config.json and any discovered project overlays."""
    cfg = json.loads(config_path.read_text(encoding="utf-8"))
    services: dict[str, dict[str, Any]] = {}
    for s in cfg.get("systemd_services") or []:
        if isinstance(s, dict) and s.get("unit"):
            services[str(s["unit"])] = dict(s)

    hosts: dict[str, dict[str, Any]] = {
        str(k): dict(v) for k, v in (cfg.get("hosts") or {}).items() if isinstance(v, dict)
    }
    watch_logs: dict[str, dict[str, Any]] = {
        str(w["name"]): dict(w) for w in (cfg.get("watch_logs") or []) if isinstance(w, dict) and w.get("name")
    }
    colab_pool = dict(cfg.get("colab_pool") or {})
    mirror_state_paths: list[Path] = []

    overlay_paths: list[Path] = [Path(str(p)) for p in (cfg.get("project_overlays") or [])]
    glob_pat = str(cfg.get("auto_discover_overlays_glob") or "").strip()
    if glob_pat:
        for match in sorted(glob.glob(glob_pat)):
            mp = Path(match)
            if mp not in overlay_paths:
                overlay_paths.append(mp)

    for ov_path in overlay_paths:
        if not ov_path.is_file():
            continue
        mirror_state_paths.append(ov_path.parent / ".fleet_watchdog_state.json")
        try:
            ov = json.loads(ov_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for hname, hcfg in (ov.get("hosts") or {}).items():
            if isinstance(hcfg, dict):
                merged_h = dict(hosts.get(hname) or {})
                merged_h.update(hcfg)
                merged_h.pop("forbidden_gpus", None)
                hosts[hname] = merged_h
        for w in ov.get("watch_logs") or []:
            if isinstance(w, dict) and w.get("name") and not str(w.get("service", "")).startswith("tgfb-"):
                watch_logs[str(w["name"])] = dict(w)

    merged = {
        "updated_utc": _utc_now(),
        "systemd_services": list(services.values()),
        "hosts": hosts,
        "colab_pool": colab_pool,
        "watch_logs": list(watch_logs.values()),
    }
    _atomic_write_json(out_registry, merged)
    return mirror_state_paths


def _mirror_watchdog_state(src_state: Path, targets: list[Path]) -> None:
    if not src_state.is_file():
        return
    for dst in targets:
        try:
            dst.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp_name = tempfile.mkstemp(prefix=f".{dst.name}.", suffix=".tmp", dir=str(dst.parent))
            os.close(fd)
            shutil.copyfile(src_state, tmp_name)
            os.replace(tmp_name, dst)
        except OSError as exc:
            print(f"[{_utc_now()}] WARNING: mirror to {dst} failed: {exc}", file=sys.stderr, flush=True)


def _kill_child(proc: subprocess.Popen[str] | None) -> None:
    if proc is None or proc.poll() is not None:
        return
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


def _handle_sig(signum: int, _frame: Any) -> None:
    global _STOP
    _STOP = True
    print(f"[{_utc_now()}] Signal {signum} received; stopping global fleet_watchdog wrapper.", flush=True)
    _kill_child(_CHILD)


def main() -> int:
    global _CHILD
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    ap.add_argument("--state-dir", type=Path, default=DEFAULT_STATE_DIR)
    ap.add_argument("--poll-s", type=int, default=60)
    ap.add_argument("--idle-s", type=float, default=120.0)
    ap.add_argument("--stall-s", type=float, default=900.0)
    ap.add_argument("--heartbeat-s", type=float, default=3600.0)
    args = ap.parse_args()

    if not WATCHDOG_SCRIPT.is_file():
        raise FileNotFoundError(f"Missing fleet_watchdog.py: {WATCHDOG_SCRIPT}")

    signal.signal(signal.SIGTERM, _handle_sig)
    signal.signal(signal.SIGINT, _handle_sig)

    merged_reg = args.state_dir / "merged_fleet_registry.json"
    state_file = args.state_dir / "fleet_watchdog_state.json"
    events_log = args.state_dir / "fleet_watchdog_events.jsonl"
    args.state_dir.mkdir(parents=True, exist_ok=True)

    while not _STOP:
        mirrors = build_merged_registry(args.config, merged_reg)
        cmd = [
            sys.executable,
            str(WATCHDOG_SCRIPT),
            "--registry", str(merged_reg),
            "--state-file", str(state_file),
            "--poll-s", str(args.poll_s),
            "--idle-s", str(args.idle_s),
            "--stall-s", str(args.stall_s),
            "--heartbeat-s", str(args.heartbeat_s),
        ]
        _CHILD = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            start_new_session=True,
        )
        stdout, stderr = _CHILD.communicate()
        rc = _CHILD.returncode
        _CHILD = None
        _mirror_watchdog_state(state_file, mirrors)
        if stdout and stdout.strip():
            last_line = stdout.strip().splitlines()[-1]
            with events_log.open("a", encoding="utf-8") as fh:
                fh.write(last_line + "\n")
            print(f"[{_utc_now()}] watchdog event rc={rc}: {last_line[:300]}", flush=True)
        elif stderr and stderr.strip():
            print(f"[{_utc_now()}] watchdog stderr rc={rc}: {stderr.strip()[:300]}", file=sys.stderr, flush=True)
        if not _STOP:
            time.sleep(5)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
