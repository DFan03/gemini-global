#!/usr/bin/env python3
"""Safe burst-node teardown, registry unregister, and desktop release alert helper."""
from __future__ import annotations

import argparse
import json
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Any

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from fleet_watchdog import atomic_write_json, load_json_safe  # noqa: E402


def parse_active_gpu_jobs(nvidia_smi_output: str) -> list[dict[str, str]]:
    """Parse `nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv,noheader` output."""
    jobs: list[dict[str, str]] = []
    for raw in nvidia_smi_output.splitlines():
        line = raw.strip()
        if not line or "no running processes" in line.lower():
            continue
        parts = [p.strip() for p in line.split(",")]
        if parts and parts[0].isdigit():
            jobs.append({
                "pid": parts[0],
                "process_name": parts[1] if len(parts) > 1 else "unknown",
                "used_memory": parts[2] if len(parts) > 2 else "unknown",
            })
    return jobs


def unregister_burst_host(registry_path: Path, alias: str) -> tuple[bool, dict[str, Any]]:
    """Atomically remove `<alias>` from `hosts` in `fleet_registry.json`."""
    reg = load_json_safe(registry_path, {"systemd_services": [], "hosts": {}})
    hosts = reg.get("hosts")
    removed = False
    if isinstance(hosts, dict) and alias in hosts:
        del hosts[alias]
        removed = True
        atomic_write_json(registry_path, reg)
    return removed, reg


def parse_units(units_csv: str | None) -> list[str]:
    """Parse comma-separated systemd user unit names."""
    if not units_csv:
        return []
    return [u.strip() for u in units_csv.split(",") if u.strip()]


def build_desktop_alert_script(title: str, message: str) -> str:
    """Build cross-platform shell snippet to show a visible desktop dialog or notification."""
    q_title = shlex.quote(title)
    q_msg = shlex.quote(message)
    apple_title = title.replace("\\", "\\\\").replace('"', '\\"')
    apple_msg = message.replace("\\", "\\\\").replace('"', '\\"')
    return (
        f"TITLE={q_title}; MSG={q_msg}; "
        "if [ \"$(uname -s)\" = \"Darwin\" ]; then "
        f"osascript -e 'display dialog \"{apple_msg}\" with title \"{apple_title}\" buttons {{\"OK\"}} default button 1 with icon note'; "
        "else "
        "export DISPLAY=\"${DISPLAY:-:0}\"; "
        "if command -v zenity >/dev/null 2>&1; then zenity --info --width=520 --title=\"$TITLE\" --text=\"$MSG\"; "
        "elif command -v kdialog >/dev/null 2>&1; then kdialog --title \"$TITLE\" --msgbox \"$MSG\"; "
        "elif command -v xmessage >/dev/null 2>&1; then xmessage -center \"$TITLE: $MSG\"; "
        "elif command -v notify-send >/dev/null 2>&1; then notify-send -u critical \"$TITLE\" \"$MSG\"; "
        "else echo \"DESKTOP_ALERT_FALLBACK: $TITLE - $MSG\"; fi; "
        "fi"
    )


def format_release_banner(alias: str, message: str) -> str:
    """Format a prominent terminal banner + bell for safe release notification."""
    border = "=" * 72
    return f"\a\n{border}\n[SAFE TO RELEASE BURST NODE: {alias}]\n{message}\n{border}\n"


def _check_remote_gpu_idle(alias: str) -> list[dict[str, str]]:
    cmd = [
        "ssh",
        "-o", "BatchMode=yes",
        "-o", "ConnectTimeout=15",
        alias,
        "nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv,noheader",
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    if res.returncode != 0:
        raise RuntimeError(f"Failed to probe GPU state on '{alias}': {res.stderr.strip() or f'rc={res.returncode}'}")
    return parse_active_gpu_jobs(res.stdout)


def _stop_systemd_units(units: list[str]) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for unit in units:
        res = subprocess.run(["systemctl", "--user", "stop", unit], capture_output=True, text=True, timeout=20)
        results.append({
            "unit": unit,
            "stopped": res.returncode == 0,
            "detail": res.stderr.strip() if res.returncode != 0 else "stopped",
        })
    return results


def _fire_desktop_alert(display_host: str, title: str, message: str) -> dict[str, Any]:
    script = build_desktop_alert_script(title, message)
    if not display_host or display_host == "local":
        cmd = ["bash", "-lc", script]
    else:
        cmd = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", display_host, script]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
        return {
            "display_host": display_host or "local",
            "gui_ok": res.returncode == 0,
            "output": (res.stdout or res.stderr).strip(),
        }
    except Exception as exc:
        return {"display_host": display_host or "local", "gui_ok": False, "output": str(exc)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--alias", required=True, help="SSH alias of the burst node to release")
    ap.add_argument("--registry", type=Path, default=None, help="Optional fleet_registry.json path")
    ap.add_argument("--units", default="", help="Comma-separated local systemd --user burst units to stop")
    ap.add_argument("--display-host", default="local", help="Desktop host for GUI alert (default: local)")
    ap.add_argument("--message", default=None, help="Custom release notification message")
    ap.add_argument("--force", action="store_true", help="Proceed even if active GPU jobs or probe errors occur")
    ap.add_argument("--dry-run", action="store_true", help="Show teardown plan without modifying units, registry, or host")
    args = ap.parse_args(argv)

    units = parse_units(args.units)
    message = args.message or f"Burst node '{args.alias}' has 0 active GPU jobs, units stopped, and is SAFE TO RELEASE."
    title = f"SAFE TO RELEASE: {args.alias}"

    if args.dry_run:
        payload = {
            "status": "DRY_RUN",
            "alias": args.alias,
            "units_to_stop": units,
            "registry": str(args.registry) if args.registry else None,
            "display_host": args.display_host,
            "message": message,
            "desktop_alert_script": build_desktop_alert_script(title, message),
        }
        print(json.dumps(payload, indent=2))
        return 0

    active_jobs: list[dict[str, str]] = []
    probe_error: str | None = None
    try:
        active_jobs = _check_remote_gpu_idle(args.alias)
    except Exception as exc:
        probe_error = str(exc)
        if not args.force:
            print(json.dumps({"status": "BLOCKED", "alias": args.alias, "reason": probe_error}), file=sys.stderr)
            return 2

    if active_jobs and not args.force:
        print(
            json.dumps({
                "status": "BLOCKED",
                "alias": args.alias,
                "reason": "active_gpu_jobs",
                "active_jobs": active_jobs,
            }),
            file=sys.stderr,
        )
        return 2

    unit_results = _stop_systemd_units(units)
    removed = False
    if args.registry:
        removed, _ = unregister_burst_host(args.registry, args.alias)

    alert_res = _fire_desktop_alert(args.display_host, title, message)
    print(format_release_banner(args.alias, message), file=sys.stderr, flush=True)
    print(
        json.dumps({
            "status": "RELEASE_READY",
            "alias": args.alias,
            "active_gpu_jobs": active_jobs,
            "probe_error": probe_error,
            "stopped_units": unit_results,
            "registry_removed": removed,
            "alert": alert_res,
        }, indent=2)
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
