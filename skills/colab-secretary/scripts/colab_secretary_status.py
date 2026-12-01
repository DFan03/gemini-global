#!/usr/bin/env python3
"""Read-only Colab session/usage monitor + persistent daily CU burn ledger.

Queries `colab sessions` and `colab usage`, maintains a daily CU burn ledger
keyed by local `YYYY-MM-DD`, reads `colab_pool_manager.py`'s authoritative
`colab_pool_status.json` (sole live state; never `pool_events.jsonl`), and emits
machine-readable JSON (`--json`) or a concise 3-line summary. Stdlib-only; zero secrets.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_REPO_ROOT = Path("/home/mini/protein-design")
DEFAULT_REPO_LEDGER = DEFAULT_REPO_ROOT / "glyco_binders" / "logs" / "colab_cu_ledger.json"
DEFAULT_FALLBACK_LEDGER = Path.home() / ".config" / "colab-cli" / "colab_cu_ledger.json"
DEFAULT_POOL_STATUS = DEFAULT_REPO_ROOT / "glyco_binders" / "logs" / "colab_pool_status.json"
DEFAULT_LEGACY_POOL_STATUS = DEFAULT_REPO_ROOT / "glyco_binders" / "runs" / "colab_pool_queue" / "pool_status.json"
DAILY_BURN_FLOOR_CU = 400.0
MIN_HOURLY_RATE_FOR_FLOOR = DAILY_BURN_FLOOR_CU / 24.0  # ~16.67 CU/hr


def resolve_colab_bin(explicit: str | None = None) -> str:
    if explicit:
        return explicit
    found = shutil.which("colab")
    if found:
        return found
    candidate = Path.home() / ".local" / "bin" / "colab"
    if candidate.exists():
        return str(candidate)
    return "colab"


def default_ledger_path() -> Path:
    if DEFAULT_REPO_ROOT.exists():
        return DEFAULT_REPO_LEDGER
    return DEFAULT_FALLBACK_LEDGER


def _atomic_write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, sort_keys=False)
            fh.write("\n")
        os.replace(tmp_name, path)
    finally:
        if os.path.exists(tmp_name):
            try:
                os.unlink(tmp_name)
            except OSError:
                pass


def _run_colab(colab_bin: str, args: list[str], *, config_path: Path | None = None, timeout_s: float = 20.0) -> tuple[int, str, str]:
    cmd = [colab_bin]
    if config_path is not None:
        cmd.extend(["--config", str(config_path)])
    cmd.extend(args)
    try:
        proc = subprocess.run(cmd, text=True, capture_output=True, timeout=timeout_s)
        return proc.returncode, proc.stdout or "", proc.stderr or ""
    except Exception as exc:
        return 1, "", str(exc)


def parse_colab_sessions(output: str) -> list[dict[str, str]]:
    sessions: list[dict[str, str]] = []
    for raw_line in output.splitlines():
        line = raw_line.strip()
        if not line or "No active sessions found" in line:
            continue
        if "|" not in line and "Hardware:" not in line:
            continue
        cleaned = re.sub(r"^\[[^\]]*\]\s*", "", line)
        parts = [p.strip() for p in cleaned.split("|")]
        endpoint = parts[0] if parts else ""
        meta: dict[str, str] = {"endpoint": endpoint, "hardware": "", "shape": "", "variant": "", "raw": line}
        for part in parts[1:]:
            if ":" in part:
                k, v = part.split(":", 1)
                key = k.strip().lower()
                if key in meta:
                    meta[key] = v.strip()
        if endpoint:
            sessions.append(meta)
    return sessions


def parse_colab_usage(output: str) -> dict[str, Any]:
    balance_cu: float | None = None
    usage_rate_cu_hr: float | None = None
    active_assignments: int | None = None

    m_bal = re.search(r"Current balance:\s*([0-9]+(?:\.[0-9]+)?)", output)
    if m_bal:
        balance_cu = round(float(m_bal.group(1)), 4)

    m_rate = re.search(r"Usage rate:\s*([0-9]+(?:\.[0-9]+)?)\s*/\s*hr", output)
    if m_rate:
        usage_rate_cu_hr = round(float(m_rate.group(1)), 4)

    m_act = re.search(r"Active assignments:\s*([0-9]+)", output)
    if m_act:
        active_assignments = int(m_act.group(1))

    return {
        "balance_cu": balance_cu,
        "usage_rate_cu_hr": usage_rate_cu_hr,
        "active_assignments": active_assignments,
    }


def update_cu_ledger(
    ledger_path: Path,
    balance_cu: float | None,
    *,
    now_local: datetime | None = None,
) -> dict[str, Any]:
    dt_local = now_local or datetime.now().astimezone()
    dt_utc = dt_local.astimezone(timezone.utc)
    date_key = dt_local.strftime("%Y-%m-%d")
    local_iso = dt_local.isoformat(timespec="seconds")
    utc_iso = dt_utc.strftime("%Y-%m-%dT%H:%M:%SZ")

    ledger: dict[str, Any] = {}
    if ledger_path.exists():
        try:
            raw = json.loads(ledger_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                ledger = raw
        except Exception:
            ledger = {}

    entry = dict(ledger.get(date_key) or {})
    if balance_cu is not None:
        bal = round(float(balance_cu), 4)
        start_bal = entry.get("start_balance_cu")
        if start_bal is None:
            start_bal = entry.get("starting_balance_cu")
        if start_bal is None:
            start_bal_f = bal
            entry.setdefault("first_seen_utc", utc_iso)
        else:
            start_bal_f = float(start_bal)
        burned = round(max(0.0, start_bal_f - bal), 2)
        entry.update(
            {
                "date": date_key,
                "start_balance_cu": start_bal_f,
                "starting_balance_cu": start_bal_f,
                "last_balance_cu": bal,
                "latest_balance_cu": bal,
                "cu_burned_today": burned,
                "updated_local": local_iso,
                "updated_utc": utc_iso,
            }
        )
        ledger[date_key] = entry
        _atomic_write_json(ledger_path, ledger)

    return {
        "ledger_path": str(ledger_path),
        "date": date_key,
        "start_balance_cu": entry.get("start_balance_cu", entry.get("starting_balance_cu")),
        "last_balance_cu": entry.get("last_balance_cu", entry.get("latest_balance_cu")),
        "cu_burned_today": entry.get("cu_burned_today", 0.0 if balance_cu is not None else None),
        "updated_local": entry.get("updated_local"),
    }


def load_pool_status(pool_status_path: Path | None) -> dict[str, Any] | None:
    if pool_status_path is None or not pool_status_path.exists():
        return None
    try:
        data = json.loads(pool_status_path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except Exception as exc:
        return {"error": f"Failed to read {pool_status_path}: {exc}"}


def build_alerts(
    *,
    usage: dict[str, Any],
    sessions: list[dict[str, str]],
    ledger: dict[str, Any],
    pool_status: dict[str, Any] | None,
    query_errors: list[str],
) -> list[dict[str, Any]]:
    alerts: list[dict[str, Any]] = []
    for err in query_errors:
        alerts.append({"code": "COLAB_QUERY_ERROR", "severity": "warn", "message": err})

    active_assignments = usage.get("active_assignments")
    rate = usage.get("usage_rate_cu_hr")
    burned = ledger.get("cu_burned_today")

    if pool_status and "error" in pool_status:
        alerts.append({"code": "POOL_STATUS_READ_ERROR", "severity": "warn", "message": str(pool_status["error"])})
        pool_status = None

    if pool_status is not None:
        qcounts = pool_status.get("queue_counts") or {}
        pending = int(qcounts.get("pending") or 0)
        running = int(qcounts.get("running") or 0)
        max_slots = int(pool_status.get("max_slots") or 2)
        active_slots = pool_status.get("active_slots") or []
        needs_work_slots = pool_status.get("needs_work_slots") or []

        if pool_status.get("idle_needs_work") or needs_work_slots:
            names = [str(s.get("slot_name") or s.get("endpoint") or "slot") for s in needs_work_slots]
            alerts.append(
                {
                    "code": "IDLE_VM_NEEDS_WORK",
                    "severity": "high",
                    "slots": names,
                    "message": f"Push next batch or productive backfill to {', '.join(names) or 'idle slot'} NOW — never leave a live VM hanging empty!",
                }
            )

        if pending > 0 and active_assignments is not None and active_assignments < max_slots:
            alerts.append(
                {
                    "code": "OPEN_SLOTS_WITH_PENDING_WORK",
                    "severity": "medium",
                    "message": f"{pending} pending job(s) in queue with only {active_assignments}/{max_slots} Colab slots active; ensure G4->A100->L4 (zero H100) allocation retries run.",
                }
            )

        if (
            (pending > 0 or running > 0)
            and rate is not None
            and rate < MIN_HOURLY_RATE_FOR_FLOOR
            and (burned is None or float(burned) < DAILY_BURN_FLOOR_CU)
        ):
            alerts.append(
                {
                    "code": "BURN_FLOOR_LAG",
                    "severity": "medium",
                    "message": f"Usage rate {rate:.2f} CU/hr (< {MIN_HOURLY_RATE_FOR_FLOOR:.2f} CU/hr for >={DAILY_BURN_FLOOR_CU:.0f} CU/day floor; burned today={burned} CU) while work exists.",
                }
            )
    else:
        if (active_assignments or 0) > 0 or sessions:
            eps = [s.get("endpoint", "?") for s in sessions]
            alerts.append(
                {
                    "code": "UNMANAGED_LIVE_SESSION",
                    "severity": "medium",
                    "sessions": eps,
                    "message": f"Live Colab VM(s) active ({', '.join(eps) or active_assignments}) without colab_pool_status.json; verify a job is running or push backfill NOW.",
                }
            )

    return alerts


def collect_status(
    *,
    colab_bin: str,
    config_path: Path | None,
    ledger_path: Path,
    pool_status_path: Path | None,
) -> dict[str, Any]:
    now_local = datetime.now().astimezone()
    now_utc = now_local.astimezone(timezone.utc)
    errors: list[str] = []

    rc_s, out_s, err_s = _run_colab(colab_bin, ["sessions"], config_path=config_path)
    if rc_s != 0:
        errors.append(f"colab sessions exited {rc_s}: {(err_s or out_s).strip()}")
    sessions = parse_colab_sessions(out_s) if rc_s == 0 else []

    rc_u, out_u, err_u = _run_colab(colab_bin, ["usage"], config_path=config_path)
    if rc_u != 0:
        errors.append(f"colab usage exited {rc_u}: {(err_u or out_u).strip()}")
    usage = parse_colab_usage(out_u) if rc_u == 0 else {"balance_cu": None, "usage_rate_cu_hr": None, "active_assignments": None}

    ledger = update_cu_ledger(ledger_path, usage.get("balance_cu"), now_local=now_local)
    pool_status = load_pool_status(pool_status_path)
    alerts = build_alerts(usage=usage, sessions=sessions, ledger=ledger, pool_status=pool_status, query_errors=errors)

    return {
        "timestamp_utc": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "timestamp_local": now_local.isoformat(timespec="seconds"),
        "daily_floor_cu": DAILY_BURN_FLOOR_CU,
        "min_hourly_rate_cu_hr": round(MIN_HOURLY_RATE_FOR_FLOOR, 4),
        "cu_burned_today": ledger.get("cu_burned_today"),
        "usage_rate_cu_hr": usage.get("usage_rate_cu_hr"),
        "balance_cu": usage.get("balance_cu"),
        "active_assignments": usage.get("active_assignments"),
        "active_sessions": sessions,
        "ledger": ledger,
        "pool_status": pool_status,
        "alerts": alerts,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Colab Secretary read-only status & daily CU ledger.")
    parser.add_argument("--json", action="store_true", help="Emit full machine-readable JSON.")
    parser.add_argument("--colab-bin", default=None, help="Path to colab CLI binary.")
    parser.add_argument("--config", type=Path, default=None, help="Optional colab --config JSON path.")
    parser.add_argument("--ledger-path", type=Path, default=default_ledger_path(), help="Path to colab_cu_ledger.json.")
    parser.add_argument(
        "--pool-status-json",
        type=Path,
        default=(
            DEFAULT_POOL_STATUS
            if DEFAULT_POOL_STATUS.exists()
            else (DEFAULT_LEGACY_POOL_STATUS if DEFAULT_LEGACY_POOL_STATUS.exists() else None)
        ),
        help="Authoritative colab_pool_status.json path from colab_pool_manager.py (sole live authority).",
    )
    args = parser.parse_args(argv)

    payload = collect_status(
        colab_bin=resolve_colab_bin(args.colab_bin),
        config_path=args.config,
        ledger_path=args.ledger_path,
        pool_status_path=args.pool_status_json,
    )

    if args.json:
        print(json.dumps(payload, indent=2))
        return 0

    sess_desc = ", ".join(f"{s['endpoint']}({s['hardware'] or '?'})" for s in payload["active_sessions"]) or "none"
    q_desc = "no colab_pool_status.json"
    if isinstance(payload["pool_status"], dict) and "queue_counts" in payload["pool_status"]:
        qc = payload["pool_status"]["queue_counts"]
        q_desc = f"pending={qc.get('pending', 0)} running={qc.get('running', 0)} done={qc.get('done', 0)} failed={qc.get('failed', 0)}"
    alert_codes = ", ".join(a["code"] for a in payload["alerts"]) or "none"
    print(f"Colab: balance={payload['balance_cu']} CU | burned_today={payload['cu_burned_today']} CU | rate={payload['usage_rate_cu_hr']} CU/hr | active={payload['active_assignments']}")
    print(f"Sessions: {sess_desc} | Pool: {q_desc}")
    print(f"Alerts: {alert_codes}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
