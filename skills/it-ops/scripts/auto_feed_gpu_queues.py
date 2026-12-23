#!/usr/bin/env python3
"""Autonomous zero-LLM GPU queue backlog feeder with fcntl.flock locking.

Polls every --interval-s (default 60s). Whenever `--pending-dir` holds fewer
than `--min-pending` job JSON files, atomically enqueues ready entries from
`--queue-json` under an exclusive `fcntl.flock` lock across the entire
read -> inspect seen -> write pending JSONs -> update queue JSON cycle.

Safety guarantees:
  - Atomic writes via tempfile + fsync + os.replace.
  - Exclusive `fcntl.flock` on `<queue-json>.lock` prevents concurrent races
    that could double-enqueue jobs or clobber `skipped`/`enqueued` statuses.
  - Idempotent: never re-enqueues any job_id already seen in pending/, running/,
    done/, failed/, quarantine_evicted/, held_t0_fail/, or cancelled_*/archived_*.
  - Preserves existing `skipped`, `skipped_seen`, `enqueued`, `done`, `failed`,
    and `disabled` entries and exact string types untouched.
  - Zero compute on login node: lightweight JSON checks + optional single-file
    `scp` of missing input structures from `--fetch-host`.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
from typing import Any, Sequence

DEFAULT_MIN_PENDING = 4
DEFAULT_BATCH_LIMIT = 4

PRESERVED_TERMINAL_STATUSES = frozenset(
    {
        "enqueued",
        "done",
        "failed",
        "skipped",
        "skipped_seen",
        "disabled",
    }
)

TERMINAL_SUBDIRS = (
    "pending",
    "running",
    "done",
    "failed",
    "quarantine_evicted",
    "held_t0_fail",
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _atomic_write_json(path: Path, payload: Any) -> None:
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


def _load_json_dict(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {}


def _seen_job_ids(queue_root: Path, pending_dir: Path) -> set[str]:
    seen: set[str] = set()
    scan_dirs: list[tuple[str, Path]] = [("pending", pending_dir)]
    if queue_root.is_dir():
        for name in TERMINAL_SUBDIRS:
            if name == "pending":
                continue
            scan_dirs.append((name, queue_root / name))
        for d in queue_root.iterdir():
            if d.is_dir() and d.name.startswith(("cancelled_", "archived_")):
                scan_dirs.append((d.name, d))

    seen_dirs: set[Path] = set()
    for name, sub in scan_dirs:
        if not sub.is_dir():
            continue
        rsub = sub.resolve()
        if rsub in seen_dirs:
            continue
        seen_dirs.add(rsub)
        for jp in sub.rglob("*.json"):
            seen.add(jp.stem)
            if name in ("pending", "running"):
                try:
                    rec = json.loads(jp.read_text(encoding="utf-8"))
                    if isinstance(rec, dict) and rec.get("job_id") is not None:
                        jid = str(rec["job_id"]).strip()
                        if jid:
                            seen.add(jid)
                except (OSError, ValueError):
                    pass
    return seen


def _count_pending(pending_dir: Path) -> int:
    if not pending_dir.is_dir():
        return 0
    return sum(1 for p in pending_dir.iterdir() if p.is_file() and p.suffix == ".json")


def _ensure_input_file(
    spec: dict[str, Any],
    *,
    fetch_host: str,
    dry_run: bool,
) -> tuple[bool, str]:
    """Ensure local input file exists when input_cif/input_file is declared."""
    local_key = "input_file" if "input_file" in spec else ("input_cif" if "input_cif" in spec else "")
    if not local_key:
        return True, "no_input_declared"
    remote_raw = str(spec.get("remote_input_file") or spec.get("work_input_cif") or "").strip()
    local_raw = str(spec.get(local_key) or "").strip()
    if not local_raw:
        return False, f"empty {local_key}"
    local_path = Path(local_raw)
    if local_path.is_file() and local_path.stat().st_size > 0:
        return True, "local_ok"
    if not remote_raw:
        return False, f"missing local {local_key} and no remote path: {local_path}"
    if dry_run:
        return True, f"dry_run_would_scp:{fetch_host}:{remote_raw}"
    local_path.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        ["scp", "-q", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15", f"{fetch_host}:{remote_raw}", str(local_path)],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    if proc.returncode != 0 or not local_path.is_file() or local_path.stat().st_size == 0:
        return False, f"scp_failed rc={proc.returncode} err={proc.stderr.strip()[:200]}"
    return True, "scp_ok"


def _normalize_spec(spec: dict[str, Any], queue_root: Path) -> dict[str, Any]:
    out = dict(spec)
    jid = str(out["job_id"])
    out["job_id"] = jid  # preserve exact string type
    if not out.get("output_dir"):
        out["output_dir"] = str(queue_root / "stage" / f"{jid}_out")
    out.setdefault("created_utc", _utc_now())
    out.setdefault("status", "pending")
    return out


def _resolve_job_spec(entry: dict[str, Any], base_dir: Path) -> dict[str, Any] | None:
    if isinstance(entry.get("spec"), dict):
        return dict(entry["spec"])
    if entry.get("spec_file"):
        sp = Path(str(entry["spec_file"]))
        if not sp.is_absolute():
            sp = base_dir / sp
        if sp.is_file():
            loaded = json.loads(sp.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                return loaded
        return None
    if entry.get("job_id") is not None and entry.get("job_type") is not None:
        return dict(entry)
    return None


def _parse_priority(val: Any, default: int = 200) -> int:
    if val is None or isinstance(val, bool):
        return default
    try:
        return int(val)
    except (TypeError, ValueError):
        return default


def feed_once(
    *,
    queue_json: Path,
    pending_dir: Path,
    queue_root: Path | None = None,
    min_pending: int | None = None,
    batch_limit: int | None = None,
    fetch_host: str = "work",
    allowed_job_types: Sequence[str] = (),
    dry_run: bool = False,
) -> dict[str, Any]:
    """Perform one flock-serialized atomic backlog refill tick."""
    queue_json = Path(queue_json)
    pending_dir = Path(pending_dir)
    qroot = Path(queue_root) if queue_root is not None else pending_dir.parent
    lock_path = queue_json.with_name(f".{queue_json.name}.lock")
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    allowed_set = {t.strip() for t in allowed_job_types if t.strip()}

    with open(lock_path, "a+", encoding="utf-8") as lock_fh:
        fcntl.flock(lock_fh.fileno(), fcntl.LOCK_EX)
        try:
            ts = _utc_now()
            cfg = _load_json_dict(queue_json)
            eff_min = int(
                min_pending
                if min_pending is not None
                else cfg.get("min_pending_threshold", DEFAULT_MIN_PENDING)
            )
            eff_batch = int(
                batch_limit
                if batch_limit is not None
                else cfg.get("batch_enqueue_limit", DEFAULT_BATCH_LIMIT)
            )
            speculative = bool(cfg.get("speculative_backfill", True))
            pending_before = _count_pending(pending_dir)
            jobs = cfg.get("jobs")
            if jobs is None:
                jobs = []
            if not isinstance(jobs, list):
                return {
                    "ts": ts,
                    "ok": False,
                    "error": f"invalid jobs list in {queue_json}",
                    "pending_before": pending_before,
                }

            result: dict[str, Any] = {
                "ts": ts,
                "ok": True,
                "dry_run": dry_run,
                "speculative_backfill": speculative,
                "min_pending_threshold": eff_min,
                "batch_enqueue_limit": eff_batch,
                "pending_before": pending_before,
                "backlog_total": len(jobs),
                "enqueued": [],
                "skipped": [],
                "warnings": [],
            }

            if pending_before >= eff_min:
                result["action"] = "noop_queue_healthy"
                result["pending_after"] = pending_before
                return result

            need = max(0, eff_min - pending_before)
            cap = min(max(need, eff_batch), max(eff_batch, eff_min))
            seen = _seen_job_ids(qroot, pending_dir)

            candidates: list[tuple[int, int, dict[str, Any], dict[str, Any]]] = []
            for idx, entry in enumerate(jobs):
                if not isinstance(entry, dict):
                    continue
                if entry.get("enabled", True) is False:
                    continue
                cur_status = str(entry.get("status") or "").strip()
                if cur_status in PRESERVED_TERMINAL_STATUSES:
                    continue
                if bool(entry.get("speculative", False)) and not speculative:
                    continue
                spec = _resolve_job_spec(entry, queue_json.parent)
                if spec is None:
                    result["warnings"].append(f"idx={idx}: unresolvable spec")
                    continue
                jid = str(spec.get("job_id") if spec.get("job_id") is not None else "").strip()
                jtype = str(spec.get("job_type") if spec.get("job_type") is not None else "").strip()
                if not jid or not jtype:
                    result["warnings"].append(f"idx={idx}: skipped empty job_id={jid!r} job_type={jtype!r}")
                    continue
                if allowed_set and jtype not in allowed_set:
                    result["warnings"].append(f"idx={idx}: skipped disallowed job_type={jtype!r}")
                    continue
                if jid in seen:
                    result["skipped"].append(jid)
                    if not dry_run:
                        entry["status"] = "skipped_seen"
                    continue
                prio = _parse_priority(spec.get("priority_score", entry.get("priority_score")), default=200)
                candidates.append((prio, idx, entry, spec))

            candidates.sort(key=lambda t: (-t[0], t[1]))
            state_dirty = bool(result["skipped"]) and not dry_run

            for _prio, _idx, entry, raw_spec in candidates[:cap]:
                jid = str(raw_spec["job_id"]).strip()
                spec = _normalize_spec(raw_spec, qroot)
                ok_in, reason = _ensure_input_file(spec, fetch_host=fetch_host, dry_run=dry_run)
                if not ok_in:
                    result["warnings"].append(f"{jid}: {reason}")
                    continue
                if dry_run:
                    result["enqueued"].append(jid)
                else:
                    _atomic_write_json(pending_dir / f"{jid}.json", spec)
                    entry["status"] = "enqueued"
                    entry["enqueued_utc"] = ts
                    result["enqueued"].append(jid)
                    state_dirty = True
                seen.add(jid)

            if state_dirty and queue_json.is_file():
                cfg["updated_utc"] = ts
                _atomic_write_json(queue_json, cfg)

            result["pending_after"] = (
                pending_before + len(result["enqueued"]) if dry_run else _count_pending(pending_dir)
            )
            if result["enqueued"]:
                result["action"] = "dry_run_would_enqueue" if dry_run else "enqueued"
            elif pending_before < eff_min:
                result["action"] = "backlog_empty_low_pending"
            else:
                result["action"] = "noop"
            return result
        finally:
            fcntl.flock(lock_fh.fileno(), fcntl.LOCK_UN)


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--queue-json", type=Path, required=True, help="Path to queue backlog JSON.")
    ap.add_argument("--pending-dir", type=Path, required=True, help="Path to queue pending/ directory.")
    ap.add_argument("--queue-root", type=Path, default=None, help="Queue root scanned for seen jobs (default: parent of --pending-dir).")
    ap.add_argument("--min-pending", type=int, default=None, help="Minimum pending queue depth before refilling.")
    ap.add_argument("--batch-limit", type=int, default=None, help="Maximum jobs enqueued per refill tick.")
    ap.add_argument("--fetch-host", default="work", help="SSH host for optional scp of missing input files.")
    ap.add_argument("--allowed-job-types", default="", help="Optional comma-separated job_type allowlist.")
    ap.add_argument("--interval-s", type=float, default=60.0, help="Poll interval in seconds for daemon mode.")
    ap.add_argument("--once", action="store_true", help="Run a single refill tick and exit.")
    ap.add_argument("--dry-run", action="store_true", help="Report planned enqueues without writing files.")
    return ap


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    allowed = [t for t in args.allowed_job_types.split(",") if t.strip()]

    if args.once or args.dry_run:
        out = feed_once(
            queue_json=args.queue_json,
            pending_dir=args.pending_dir,
            queue_root=args.queue_root,
            min_pending=args.min_pending,
            batch_limit=args.batch_limit,
            fetch_host=args.fetch_host,
            allowed_job_types=allowed,
            dry_run=bool(args.dry_run),
        )
        print(json.dumps(out), flush=True)
        return 0 if out.get("ok") else 1

    while True:
        try:
            out = feed_once(
                queue_json=args.queue_json,
                pending_dir=args.pending_dir,
                queue_root=args.queue_root,
                min_pending=args.min_pending,
                batch_limit=args.batch_limit,
                fetch_host=args.fetch_host,
                allowed_job_types=allowed,
                dry_run=False,
            )
        except Exception as exc:
            out = {"ts": _utc_now(), "ok": False, "error": f"{type(exc).__name__}: {exc}"}
        print(json.dumps(out), flush=True)
        time.sleep(max(10.0, float(args.interval_s)))


if __name__ == "__main__":
    raise SystemExit(main())
