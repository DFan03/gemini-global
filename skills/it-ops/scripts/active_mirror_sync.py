#!/usr/bin/env python3
"""Active dst <- src incremental mirror sync + credit burn guard.

Zero heavy payload traffic passes through the login/orchestration node:
  - Runs `rsync` ON `--dst-host` (via SSH, or locally when `--dst-host local`),
    pulling directly from `--src-host`.
  - Enforces `raw_dcd == 0`: includes `*_protein.dcd` strictly BEFORE excluding
    raw solvated `*.dcd`, and runs a post-sync mirror audit verifying 0 raw DCDs.
  - Tracks conservative credit burn from `--budget-json`, writes `--status-json`
    atomically, optionally mirrors status JSON to `--dst-host`, and fires
    idempotent once-only threshold alerts/actions for:
      healthy -> warn -> drain -> cutoff.

Budget JSON schema (minimum required keys):
  {
    "start_utc": "2026-12-22T00:00:00Z",
    "start_credits": 100.0,
    "burn_rate_cr_per_hr": 10.0,
    "warn_credits": 15.0,
    "drain_credits": 10.0,
    "cutoff_credits": 6.0,
    "sync_interval_s": 300
  }
Optional keys in budget JSON:
  "src_dir", "dst_dir", "include_patterns", "exclude_patterns", "exclude_dirs".
"""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import shlex
import signal
import subprocess
import tempfile
import time
from typing import Any, Callable, Sequence

ALARM_SOUND_CMD_DOUBLE = (
    'export XDG_RUNTIME_DIR="/run/user/$(id -u)" && '
    "pw-play /usr/share/sounds/freedesktop/stereo/complete.oga && "
    "sleep 0.25 && "
    "pw-play /usr/share/sounds/freedesktop/stereo/complete.oga"
)
ALARM_SOUND_CMD_TRIPLE = (
    'export XDG_RUNTIME_DIR="/run/user/$(id -u)" && '
    "pw-play /usr/share/sounds/freedesktop/stereo/complete.oga && "
    "sleep 0.2 && "
    "pw-play /usr/share/sounds/freedesktop/stereo/complete.oga && "
    "sleep 0.2 && "
    "pw-play /usr/share/sounds/freedesktop/stereo/complete.oga"
)

# First-match-wins rsync filter defaults:
# 1) Exclude heavy/cache directories before any include.
# 2) Exclude unwanted extensions/patterns before broad includes.
# 3) Include `*_protein.dcd` strictly BEFORE excluding `*.dcd`.
# 4) Whitelist compact irreplaceable artifacts.
# 5) Descend into remaining directories, then drop everything else.
DEFAULT_EXCLUDE_DIRS = (
    "*jax_cache*/",
    "__pycache__/",
)
DEFAULT_EXCLUDE_PATTERNS = (
    "*jax_cache*",
    "*msa*",
    "*.a3m",
    "*.hhr",
    "*.tar*",
    "*.npz",
    "*.pkl",
    "*.pt",
    "*.ckpt",
    "*_solvated.pdb",
    "*_minimized.pdb",
    "*.xml",
    "*.chk",
)
INCLUDE_BEFORE_DCD_EXCLUDE = (
    "*_protein.dcd",
)
EXCLUDE_RAW_DCD = (
    "*.dcd",
)
DEFAULT_INCLUDE_PATTERNS = (
    "*_protein.pdb",
    "*_summary*.json",
    "*confidences*.json",
    "*ranking_scores*.csv",
    "*.cif",
    "*.tsv",
    "*.log",
    "*.done*",
    "*.meta.json",
    "*_meta.json",
    "manifest*.json",
    "verdict*.json",
)

STOP_REQUESTED = False


def _utc_now_dt() -> datetime:
    return datetime.now(timezone.utc)


def _fmt_utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_utc(ts: str) -> datetime:
    s = ts.strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _is_local_host(host: str) -> bool:
    return host.strip().lower() in ("", "local", "localhost", "127.0.0.1")


def _handle_stop(signum: int, _frame: Any) -> None:
    global STOP_REQUESTED
    STOP_REQUESTED = True
    _log(f"signal {signum} received — stopping cleanly after current cycle")


def _log(msg: str) -> None:
    print(f"[{_fmt_utc(_utc_now_dt())}] [mirror-sync] {msg}", flush=True)


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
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


def _load_json(path: Path, default: dict[str, Any]) -> dict[str, Any]:
    if not path.is_file():
        return dict(default)
    data = json.loads(path.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else dict(default)


def _run_subprocess_pg(
    cmd: list[str],
    *,
    timeout_sec: float,
    input_text: str | None = None,
) -> tuple[int, str, str]:
    """Run subprocess in its own session and kill the entire process group on timeout."""
    proc = subprocess.Popen(
        cmd,
        stdin=subprocess.PIPE if input_text is not None else subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        start_new_session=True,
    )
    try:
        out, err = proc.communicate(input=input_text, timeout=timeout_sec)
        return int(proc.returncode), out or "", err or ""
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        try:
            out, err = proc.communicate(timeout=5.0)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            out, err = proc.communicate()
        return 124, out or "", f"TIMEOUT after {timeout_sec}s: {err or ''}".strip()


def _run_on_host(
    host: str,
    shell_cmd: str,
    *,
    timeout_sec: float,
    input_text: str | None = None,
) -> tuple[int, str, str]:
    if _is_local_host(host):
        return _run_subprocess_pg(
            ["bash", "-lc", shell_cmd],
            timeout_sec=timeout_sec,
            input_text=input_text,
        )
    return _run_subprocess_pg(
        ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15", host, shell_cmd],
        timeout_sec=timeout_sec,
        input_text=input_text,
    )


def build_rsync_filter_args(
    *,
    include_patterns: Sequence[str] = (),
    exclude_patterns: Sequence[str] = (),
    exclude_dirs: Sequence[str] = (),
) -> list[str]:
    """Return ordered rsync filter args enforcing `*_protein.dcd` before `*.dcd`."""
    args: list[str] = []
    for pat in (*DEFAULT_EXCLUDE_DIRS, *exclude_dirs):
        args.append(f"--exclude={pat}")
    for pat in (*DEFAULT_EXCLUDE_PATTERNS, *exclude_patterns):
        args.append(f"--exclude={pat}")
    # Critical invariant: include stripped protein DCDs strictly BEFORE excluding raw *.dcd
    for pat in INCLUDE_BEFORE_DCD_EXCLUDE:
        args.append(f"--include={pat}")
    for pat in EXCLUDE_RAW_DCD:
        args.append(f"--exclude={pat}")
    for pat in (*DEFAULT_INCLUDE_PATTERNS, *include_patterns):
        args.append(f"--include={pat}")
    args.append("--include=*/")
    args.append("--exclude=*")
    return args


def _ensure_trailing_slash(p: str) -> str:
    return p if p.endswith("/") else p + "/"


def parse_rsync_stats(output: str) -> dict[str, int]:
    """Parse key metrics from `rsync --stats` output."""
    def _extract_int(pattern: str) -> int:
        m = re.search(pattern, output)
        if not m:
            return 0
        return int(m.group(1).replace(",", ""))

    return {
        "total_files": _extract_int(r"Number of files:\s*([0-9,]+)"),
        "regular_files": _extract_int(r"Number of regular files:\s*([0-9,]+)"),
        "files_transferred": _extract_int(r"Number of regular files transferred:\s*([0-9,]+)"),
        "total_file_size_bytes": _extract_int(r"Total file size:\s*([0-9,]+)"),
        "transferred_file_size_bytes": _extract_int(r"Total transferred file size:\s*([0-9,]+)"),
        "bytes_sent": _extract_int(r"Total bytes sent:\s*([0-9,]+)"),
        "bytes_received": _extract_int(r"Total bytes received:\s*([0-9,]+)"),
    }


def compute_budget_status(budget: dict[str, Any], now_utc: datetime | None = None) -> dict[str, Any]:
    """Compute elapsed hours, burned/remaining credits, ETA-zero, and threshold phase.

    Phases transition monotonically as remaining credits decrease:
      healthy -> warn -> drain -> cutoff
    """
    now = now_utc or _utc_now_dt()
    start_dt = _parse_utc(str(budget["start_utc"]))
    start_credits = float(budget["start_credits"])
    burn_rate = float(budget["burn_rate_cr_per_hr"])
    if burn_rate <= 0.0:
        raise ValueError(f"burn_rate_cr_per_hr must be > 0, got {burn_rate}")

    warn_cr = float(budget["warn_credits"])
    drain_cr = float(budget["drain_credits"])
    if "cutoff_credits" in budget:
        cutoff_cr = float(budget["cutoff_credits"])
    else:
        cutoff_cr = float(budget["cutoff_alert_credits"])

    elapsed_hr = max(0.0, (now - start_dt).total_seconds() / 3600.0)
    burned_cr = elapsed_hr * burn_rate
    remaining_raw = start_credits - burned_cr
    remaining_cr = max(0.0, remaining_raw)
    hours_remaining = remaining_cr / burn_rate
    eta_zero_dt = start_dt + timedelta(hours=start_credits / burn_rate)

    if remaining_raw <= cutoff_cr:
        phase = "cutoff"
    elif remaining_raw <= drain_cr:
        phase = "drain"
    elif remaining_raw <= warn_cr:
        phase = "warn"
    else:
        phase = "healthy"

    return {
        "updated_utc": _fmt_utc(now),
        "start_utc": _fmt_utc(start_dt),
        "start_credits": start_credits,
        "burn_rate_cr_per_hr": burn_rate,
        "warn_credits": warn_cr,
        "drain_credits": drain_cr,
        "cutoff_credits": cutoff_cr,
        "elapsed_hr": round(elapsed_hr, 4),
        "burned_cr": round(burned_cr, 3),
        "remaining_cr": round(remaining_cr, 3),
        "remaining_cr_raw": round(remaining_raw, 3),
        "hours_remaining": round(hours_remaining, 4),
        "eta_zero_utc": _fmt_utc(eta_zero_dt),
        "phase": phase,
    }


def verify_mirror(
    *,
    dst_host: str,
    dst_dir: str,
    timeout_sec: float = 60.0,
) -> dict[str, Any]:
    """Verify mirror invariants on dst_host: counts, MB, and raw_dcd == 0."""
    dst = shlex.quote(_ensure_trailing_slash(dst_dir))
    check_cmd = (
        f"test -d {dst} && "
        f"echo TOTAL_FILES=$(find {dst} -type f | wc -l) && "
        f"echo TOTAL_MB=$(du -sm {dst} | awk '{{print $1}}') && "
        f"echo RAW_DCD=$(find {dst} -type f -name '*.dcd' ! -name '*_protein.dcd' | wc -l) && "
        f"echo PROTEIN_DCD=$(find {dst} -type f -name '*_protein.dcd' | wc -l) && "
        f"echo CIF_COUNT=$(find {dst} -type f -name '*.cif' | wc -l) && "
        f"echo JAX_CACHE_FILES=$(find {dst} -type f -path '*jax_cache*' | wc -l)"
    )
    rc, out, err = _run_on_host(dst_host, check_cmd, timeout_sec=timeout_sec)
    parsed: dict[str, Any] = {"rc": rc, "stderr": err.strip()[:500]}
    for line in out.splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            k = k.strip().lower()
            try:
                parsed[k] = int(v.strip())
            except ValueError:
                parsed[k] = v.strip()
    return parsed


def run_direct_pull_sync(
    *,
    src_host: str,
    dst_host: str,
    src_dir: str,
    dst_dir: str,
    include_patterns: Sequence[str] = (),
    exclude_patterns: Sequence[str] = (),
    exclude_dirs: Sequence[str] = (),
    timeout_sec: float = 300.0,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Execute rsync directly ON dst_host pulling from src_host (zero login-node payload)."""
    src_root = _ensure_trailing_slash(src_dir)
    dst_root = _ensure_trailing_slash(dst_dir)
    filter_args = build_rsync_filter_args(
        include_patterns=include_patterns,
        exclude_patterns=exclude_patterns,
        exclude_dirs=exclude_dirs,
    )
    filter_str = " ".join(shlex.quote(a) for a in filter_args)
    dry_flag = "--dry-run " if dry_run else ""
    src_spec = src_root if _is_local_host(src_host) else f"{src_host}:{src_root}"
    ssh_flag = "" if _is_local_host(src_host) else "-e 'ssh -o BatchMode=yes -o ConnectTimeout=15' "
    rsync_cmd = (
        f"mkdir -p {shlex.quote(dst_root)} && "
        f"rsync -azm --stats --timeout=60 --partial {dry_flag}"
        f"{ssh_flag}{filter_str} "
        f"{shlex.quote(src_spec)} {shlex.quote(dst_root)}"
    )
    t0 = time.monotonic()
    rc, out, err = _run_on_host(dst_host, rsync_cmd, timeout_sec=timeout_sec)
    elapsed_s = round(time.monotonic() - t0, 2)
    result: dict[str, Any] = {
        "utc": _fmt_utc(_utc_now_dt()),
        "rc": rc,
        "elapsed_s": elapsed_s,
        "dry_run": dry_run,
        "src_host": src_host,
        "dst_host": dst_host,
        "src_dir": src_root,
        "dst_dir": dst_root,
        "rsync_stats": parse_rsync_stats(out),
        "stderr": err.strip()[:1000],
    }
    if rc == 0 and not dry_run:
        result["verify"] = verify_mirror(dst_host=dst_host, dst_dir=dst_root, timeout_sec=60.0)
    return result


def write_drain_sentinel(
    *,
    dst_host: str,
    src_host: str,
    drain_file: str,
    budget_status: dict[str, Any],
    timeout_sec: float = 45.0,
) -> tuple[int, str]:
    """Atomically write drain sentinel JSON on src_host (directly or via dst_host hop)."""
    payload = json.dumps(
        {
            "drain_mode": True,
            "written_utc": budget_status["updated_utc"],
            "remaining_cr": budget_status["remaining_cr"],
            "eta_zero_utc": budget_status["eta_zero_utc"],
            "source": "active_mirror_sync.py",
        },
        indent=2,
    )
    drain_dir = os.path.dirname(drain_file) or "."
    tmp_path = f"{drain_file}.tmp"
    inner = (
        f"mkdir -p {shlex.quote(drain_dir)} && "
        f"printf '%s\\n' {shlex.quote(payload)} > {shlex.quote(tmp_path)} && "
        f"mv -f {shlex.quote(tmp_path)} {shlex.quote(drain_file)} && "
        f"test -f {shlex.quote(drain_file)}"
    )
    if _is_local_host(src_host):
        rc, _out, err = _run_on_host(dst_host, inner, timeout_sec=timeout_sec)
    else:
        outer = f"ssh -o BatchMode=yes -o ConnectTimeout=15 {shlex.quote(src_host)} {shlex.quote(inner)}"
        rc, _out, err = _run_on_host(dst_host, outer, timeout_sec=timeout_sec)
    return rc, err.strip()[:500]


def ring_alarm(
    *,
    alarm_host: str,
    title: str,
    body: str,
    loud: bool = False,
    timeout_sec: float = 30.0,
) -> tuple[int, str]:
    """Ring PipeWire chime + best-effort desktop notify-send on alarm_host."""
    if not alarm_host:
        return 0, "alarm_host unset (log-only)"
    sound_cmd = ALARM_SOUND_CMD_TRIPLE if loud else ALARM_SOUND_CMD_DOUBLE
    remote_cmd = (
        f"{sound_cmd} && "
        f'(export DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/$(id -u)/bus"; '
        f"command -v notify-send >/dev/null 2>&1 && "
        f"notify-send -u critical {shlex.quote(title)} {shlex.quote(body)} >/dev/null 2>&1 || true)"
    )
    rc, _out, err = _run_on_host(alarm_host, remote_cmd, timeout_sec=timeout_sec)
    return rc, err.strip()[:500]


def upload_status_json(
    *,
    dst_host: str,
    dst_status_json: str,
    payload: dict[str, Any],
    timeout_sec: float = 30.0,
) -> tuple[int, str]:
    """Atomically write tiny status JSON on dst_host."""
    parent = os.path.dirname(dst_status_json) or "."
    tmp_path = f"{dst_status_json}.tmp"
    text = json.dumps(payload, indent=2) + "\n"
    remote_cmd = (
        f"mkdir -p {shlex.quote(parent)} && "
        f"cat > {shlex.quote(tmp_path)} && "
        f"mv -f {shlex.quote(tmp_path)} {shlex.quote(dst_status_json)}"
    )
    rc, _out, err = _run_on_host(dst_host, remote_cmd, timeout_sec=timeout_sec, input_text=text)
    return rc, err.strip()[:500]


def evaluate_and_trigger_alerts(
    *,
    src_host: str,
    budget_status: dict[str, Any],
    alerts_fired: dict[str, Any],
    alarm_fn: Callable[..., tuple[int, str]],
    drain_fn: Callable[..., tuple[int, str]] | None,
    final_sync_fn: Callable[[], dict[str, Any]],
    dry_run: bool = False,
) -> list[str]:
    """Fire idempotent once-only threshold alerts (warn -> drain -> cutoff)."""
    rem = float(budget_status["remaining_cr_raw"])
    warn_cr = float(budget_status["warn_credits"])
    drain_cr = float(budget_status["drain_credits"])
    cutoff_cr = float(budget_status["cutoff_credits"])
    hrs = float(budget_status["hours_remaining"])
    eta = str(budget_status["eta_zero_utc"])
    now_s = str(budget_status["updated_utc"])
    triggered: list[str] = []

    def _already_ok(key: str) -> bool:
        rec = alerts_fired.get(key)
        return isinstance(rec, dict) and rec.get("ok") is True

    if rem <= warn_cr and not _already_ok("warn"):
        title = f"{src_host} ~{warn_cr:.1f} cr left — active sync healthy"
        body = f"Remaining ~{max(0.0, rem):.1f} cr (~{hrs:.2f}h, ETA zero {eta})."
        if dry_run:
            _log(f"[DRY-RUN] would trigger warn alert: {title} | {body}")
        else:
            rc, err = alarm_fn(title=title, body=body, loud=False)
            alerts_fired["warn"] = {
                "attempted_utc": now_s,
                "remaining_cr": round(max(0.0, rem), 3),
                "ok": rc == 0,
                "rc": rc,
                "detail": err,
            }
            if rc == 0:
                triggered.append("warn")
                _log(f"ALERT fired warn: {body}")
            else:
                _log(f"ALERT failed warn (rc={rc}): {err}")

    if rem <= drain_cr and not _already_ok("drain"):
        title = f"{src_host} ~{drain_cr:.1f} cr left — entering drain window"
        body = f"Remaining ~{max(0.0, rem):.1f} cr (~{hrs:.2f}h, ETA zero {eta}). Drain sentinel triggered."
        if dry_run:
            _log(f"[DRY-RUN] would write drain sentinel and trigger drain alert: {title}")
        else:
            d_rc, d_err = drain_fn(budget_status=budget_status) if drain_fn else (0, "drain_file unset")
            a_rc, a_err = alarm_fn(title=title, body=body, loud=False)
            ok = d_rc == 0 and a_rc == 0
            alerts_fired["drain"] = {
                "attempted_utc": now_s,
                "remaining_cr": round(max(0.0, rem), 3),
                "ok": ok,
                "drain_rc": d_rc,
                "drain_err": d_err,
                "alarm_rc": a_rc,
                "alarm_err": a_err,
            }
            if ok:
                triggered.append("drain")
                _log(f"ALERT fired drain: {body}")
            else:
                _log(f"ALERT partial/failed drain (drain_rc={d_rc} {d_err}; alarm_rc={a_rc} {a_err})")

    if rem <= cutoff_cr and not _already_ok("cutoff"):
        if dry_run:
            _log("[DRY-RUN] would run final verified sync and trigger cutoff loud alarm")
        else:
            final_res = final_sync_fn()
            verify = final_res.get("verify") or {}
            raw_dcd = verify.get("raw_dcd", -1)
            sync_ok = final_res.get("rc") == 0 and verify.get("rc") == 0 and raw_dcd == 0
            if not sync_ok:
                alerts_fired["cutoff"] = {
                    "attempted_utc": now_s,
                    "remaining_cr": round(max(0.0, rem), 3),
                    "ok": False,
                    "final_sync_ok": False,
                    "final_sync_rc": final_res.get("rc"),
                    "raw_dcd": raw_dcd,
                    "detail": final_res.get("stderr", ""),
                }
                _log(
                    f"ALERT cutoff final sync NOT clean (rc={final_res.get('rc')}, "
                    f"verify_rc={verify.get('rc')}, raw_dcd={raw_dcd}) — will retry next cycle"
                )
            else:
                title = f"{src_host} ~{cutoff_cr:.1f} cr left — FINAL SYNC VERIFIED, SAFE TO RELEASE"
                body = (
                    f"Remaining ~{max(0.0, rem):.1f} cr (~{hrs:.2f}h, ETA zero {eta}). "
                    f"Mirror: {verify.get('total_files', 0)} files / {verify.get('total_mb', 0)} MB, raw_dcd=0."
                )
                a_rc, a_err = alarm_fn(title=title, body=body, loud=True)
                alerts_fired["cutoff"] = {
                    "attempted_utc": now_s,
                    "remaining_cr": round(max(0.0, rem), 3),
                    "ok": a_rc == 0,
                    "final_sync_ok": True,
                    "final_sync_verify": verify,
                    "alarm_rc": a_rc,
                    "alarm_err": a_err,
                }
                if a_rc == 0:
                    triggered.append("cutoff")
                    _log(f"ALERT fired cutoff (FINAL SYNC + ALARM OK): {body}")
                else:
                    _log(f"ALERT cutoff final sync OK but alarm failed (rc={a_rc}): {a_err}")

    return triggered


def run_cycle(args: argparse.Namespace) -> tuple[int, dict[str, Any]]:
    budget: dict[str, Any] | None = None
    if args.budget_json:
        budget = json.loads(Path(args.budget_json).read_text(encoding="utf-8"))

    src_dir = args.src_dir or (str(budget["src_dir"]) if budget and "src_dir" in budget else "")
    dst_dir = args.dst_dir or (str(budget["dst_dir"]) if budget and "dst_dir" in budget else "")
    if not src_dir or not dst_dir:
        raise ValueError("Both --src-dir and --dst-dir are required (via CLI or --budget-json).")

    extra_inc = list(args.include_pattern or ())
    extra_exc = list(args.exclude_pattern or ())
    extra_exc_dirs = list(args.exclude_dir or ())
    if budget:
        extra_inc.extend(str(x) for x in (budget.get("include_patterns") or ()))
        extra_exc.extend(str(x) for x in (budget.get("exclude_patterns") or ()))
        extra_exc_dirs.extend(str(x) for x in (budget.get("exclude_dirs") or ()))

    status_path = Path(args.status_json) if args.status_json else None
    prev = _load_json(status_path, {"alerts_fired": {}}) if status_path else {"alerts_fired": {}}
    alerts_fired = prev.get("alerts_fired") if isinstance(prev.get("alerts_fired"), dict) else {}

    budget_status = compute_budget_status(budget) if budget else {
        "updated_utc": _fmt_utc(_utc_now_dt()),
        "phase": "untracked",
    }

    sync_res = run_direct_pull_sync(
        src_host=args.src_host,
        dst_host=args.dst_host,
        src_dir=src_dir,
        dst_dir=dst_dir,
        include_patterns=extra_inc,
        exclude_patterns=extra_exc,
        exclude_dirs=extra_exc_dirs,
        timeout_sec=float(args.sync_timeout_s),
        dry_run=args.dry_run,
    )

    triggered: list[str] = []
    if budget and not args.skip_alerts:
        drain_fn = None
        if args.drain_file:
            drain_fn = lambda *, budget_status: write_drain_sentinel(
                dst_host=args.dst_host,
                src_host=args.src_host,
                drain_file=args.drain_file,
                budget_status=budget_status,
            )
        triggered = evaluate_and_trigger_alerts(
            src_host=args.src_host,
            budget_status=budget_status,
            alerts_fired=alerts_fired,
            alarm_fn=lambda *, title, body, loud=False: ring_alarm(
                alarm_host=args.alarm_host, title=title, body=body, loud=loud
            ),
            drain_fn=drain_fn,
            final_sync_fn=lambda: run_direct_pull_sync(
                src_host=args.src_host,
                dst_host=args.dst_host,
                src_dir=src_dir,
                dst_dir=dst_dir,
                include_patterns=extra_inc,
                exclude_patterns=extra_exc,
                exclude_dirs=extra_exc_dirs,
                timeout_sec=float(args.sync_timeout_s),
                dry_run=False,
            ),
            dry_run=args.dry_run,
        )

    verify = sync_res.get("verify") or {}
    verify_ok = args.dry_run or (verify.get("rc") == 0 and verify.get("raw_dcd") == 0)
    cycle_ok = sync_res.get("rc") == 0 and verify_ok

    interval_s = float(
        args.interval_s
        if args.interval_s is not None
        else (budget.get("sync_interval_s", 300.0) if budget else 300.0)
    )
    status_payload: dict[str, Any] = {
        **budget_status,
        "src_host": args.src_host,
        "dst_host": args.dst_host,
        "src_dir": src_dir,
        "dst_dir": dst_dir,
        "sync_interval_s": interval_s,
        "last_sync": sync_res,
        "last_sync_ok": cycle_ok,
        "alerts_fired": alerts_fired,
        "alerts_triggered_this_cycle": triggered,
        "total_sync_cycles": int(prev.get("total_sync_cycles", 0)) + 1,
        "total_sync_failures": int(prev.get("total_sync_failures", 0)) + (0 if cycle_ok else 1),
    }
    if not cycle_ok:
        status_payload["last_error"] = (
            f"sync_rc={sync_res.get('rc')} verify_rc={verify.get('rc')} "
            f"raw_dcd={verify.get('raw_dcd')} stderr={sync_res.get('stderr', '')}"
        )

    if not args.dry_run and status_path is not None:
        _atomic_write_json(status_path, status_payload)
        if args.dst_status_json:
            up_rc, up_err = upload_status_json(
                dst_host=args.dst_host,
                dst_status_json=args.dst_status_json,
                payload=status_payload,
            )
            if up_rc != 0:
                _log(f"WARN: failed to mirror status JSON to {args.dst_host} (rc={up_rc}): {up_err}")

    stats = sync_res.get("rsync_stats") or {}
    rem_str = f"{budget_status['remaining_cr']:.2f}cr" if "remaining_cr" in budget_status else "n/a"
    _log(
        f"phase={budget_status['phase']} rem={rem_str} | "
        f"sync_rc={sync_res['rc']} t={sync_res['elapsed_s']}s "
        f"xfer_files={stats.get('files_transferred', 0)} "
        f"total_files={verify.get('total_files', 'n/a')} "
        f"total_mb={verify.get('total_mb', 'n/a')} "
        f"raw_dcd={verify.get('raw_dcd', 'n/a')}"
    )
    return (0 if cycle_ok else 1), status_payload


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--src-host", required=True, help="Source SSH host/alias (or 'local').")
    ap.add_argument("--dst-host", required=True, help="Destination SSH host/alias where rsync runs (or 'local').")
    ap.add_argument("--src-dir", default="", help="Source directory on --src-host.")
    ap.add_argument("--dst-dir", default="", help="Destination mirror directory on --dst-host.")
    ap.add_argument("--budget-json", default="", help="Optional budget JSON for credit burn tracking.")
    ap.add_argument("--status-json", default="", help="Optional local atomic status JSON path.")
    ap.add_argument("--dst-status-json", default="", help="Optional status JSON path mirrored onto --dst-host.")
    ap.add_argument("--drain-file", default="", help="Optional drain sentinel path written on --src-host at drain phase.")
    ap.add_argument("--alarm-host", default="", help="Optional SSH host for PipeWire/notify-send threshold alerts.")
    ap.add_argument("--interval-s", type=float, default=None, help="Sync interval in seconds (overrides budget JSON).")
    ap.add_argument("--sync-timeout-s", type=float, default=300.0, help="Per-rsync timeout in seconds.")
    ap.add_argument("--include-pattern", action="append", default=[], help="Extra rsync --include pattern (repeatable).")
    ap.add_argument("--exclude-pattern", action="append", default=[], help="Extra rsync --exclude pattern (repeatable).")
    ap.add_argument("--exclude-dir", action="append", default=[], help="Extra rsync excluded dir pattern (repeatable).")
    ap.add_argument("--once", action="store_true", help="Run a single sync + budget tick and exit.")
    ap.add_argument("--dry-run", action="store_true", help="Run rsync --dry-run without modifying mirror or firing alarms.")
    ap.add_argument("--skip-alerts", action="store_true", help="Skip threshold alarm evaluation.")
    return ap


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    signal.signal(signal.SIGTERM, _handle_stop)
    signal.signal(signal.SIGINT, _handle_stop)

    if args.once:
        rc, _payload = run_cycle(args)
        return rc

    budget = json.loads(Path(args.budget_json).read_text(encoding="utf-8")) if args.budget_json else {}
    interval = float(args.interval_s if args.interval_s is not None else budget.get("sync_interval_s", 300.0))
    _log(
        f"STARTED active mirror sync interval={interval}s "
        f"src={args.src_host}:{args.src_dir or budget.get('src_dir', '')} -> "
        f"dst={args.dst_host}:{args.dst_dir or budget.get('dst_dir', '')}"
    )
    while not STOP_REQUESTED:
        try:
            run_cycle(args)
        except Exception as exc:
            _log(f"CYCLE ERROR: {type(exc).__name__}: {exc}")
        deadline = time.monotonic() + max(5.0, interval)
        while not STOP_REQUESTED and time.monotonic() < deadline:
            time.sleep(min(2.0, max(0.1, deadline - time.monotonic())))
    _log("EXITING cleanly.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
