#!/usr/bin/env python3
"""Global project-agnostic Colab GPU Pool Manager (it-ops).

Accepts tasks from ANY project via ~/.gemini/state/colab_queue/{pending,running,done,failed}/.
Follows ~/.gemini/GEMINI.md & colab-secretary/SKILL.md:
- Tier policy: G4 / A100 default for non-AF3; AF3 (af3_batch) strictly A100 / L4
  (G4 Blackwell sm_120 is BLOCKED from AF3 3.0.1); L4 allowed for MD and for
  AF3/RFD4 when A100/G4 are unavailable (e.g. HTTP 503) AND estimated_vram_mib
  fits L4 with safety margin (<= 20,990 MiB). NEVER T4 or H100.
  - Cooldown policy: enforces 300s per-tier cooldowns (persisted on disk) on
    HTTP 429/502/503/504, rate-limit, quota, or precondition errors.
  - Tier-matched JAX cache & 10 MiB chunked transfer (safe under 32 MB GFE cap).
  - Persistent keep-warm: auto_stop_on_idle=False (never closes live VMs).
  - Zero rclone on Colab (Upstream Issue #364): mints short-lived OAuth2 token
    locally and streams Drive REST v3 (?alt=media), then immediate token unlink.
  - Dedicated 2nd-kernel WebSocket keepalive (rotating at 2700s).
"""
from __future__ import annotations

import argparse
import base64
import dataclasses
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shlex
import signal
import subprocess
import sys
import tempfile
import threading
import time
from typing import Any
import uuid

GUARD_DIR = Path.home() / ".gemini" / "skills" / "colab-secretary" / "scripts"
if str(GUARD_DIR) not in sys.path:
    sys.path.insert(0, str(GUARD_DIR))

import colab_runtime_guard as guard  # noqa: E402

STATE_DIR = Path.home() / ".gemini" / "state" / "colab_pool"
QUEUE_DIR = Path.home() / ".gemini" / "state" / "colab_queue"
STATUS_JSON = STATE_DIR / "pool_status.json"
EVENTS_JSONL = STATE_DIR / "pool_events.jsonl"
OWNED_SESSIONS_JSON = STATE_DIR / "owned_sessions.json"
COOLDOWNS_JSON = STATE_DIR / "tier_cooldowns.json"
STAGING_DIR = STATE_DIR / "work_staging"
LOG_FILE = STATE_DIR / "colab_pool.log"

COLAB_BIN = Path.home() / ".local" / "bin" / "colab"
COLAB_CONFIG = Path.home() / ".config" / "colab-cli" / "sessions.json"
RCLONE_CONF = Path.home() / ".config" / "rclone" / "rclone.conf"

SESSION_PREFIX = "fleet-gpu-"
CU_RATE_BY_TIER = {"A100": 8.16, "L4": 2.33, "G4": 11.20}
FORBIDDEN_TIERS = {"T4", "H100"}
AF3_BLOCKED_TIERS = {"G4", "T4", "H100"}
AF3_ALLOWED_TIERS = ("A100", "L4")
JAX_CACHE_BY_TIER = {
    "A100": "jax_cache_A100.tar.zst",
    "L4": "jax_cache_L4.tar.zst",
}
L4_VRAM_MIB = 22490
L4_SAFETY_MARGIN_MIB = 1500
TIER_COOLDOWN_S = 300.0
UPLOAD_CHUNK_BYTES = 10 * 1024 * 1024
DOWNLOAD_CHUNK_BYTES = 10 * 1024 * 1024
_COOLDOWN_ERROR_RE = re.compile(
    r"\b(?:429|502|503|504)\b|rate[\s_-]*limit|too many requests|quota|resource[\s_-]*exhausted|temporarily unavailable|precondition failed",
    re.I,
)

_LOG_LOCK = threading.Lock()
_EVENT_LOCK = threading.Lock()
_STOP_EVENT = threading.Event()


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def log_msg(msg: str) -> None:
    line = f"[{utc_now()}] {msg}"
    with _LOG_LOCK:
        print(line, flush=True)
        try:
            STATE_DIR.mkdir(parents=True, exist_ok=True)
            with LOG_FILE.open("a", encoding="utf-8") as fh:
                fh.write(line + "\n")
        except OSError:
            pass


def emit_event(event_type: str, **fields: Any) -> None:
    rec = {"utc": utc_now(), "event": event_type, **fields}
    with _EVENT_LOCK:
        try:
            STATE_DIR.mkdir(parents=True, exist_ok=True)
            with EVENTS_JSONL.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec) + "\n")
        except OSError:
            pass


def atomic_write_json(path: Path, payload: dict[str, Any], mode: int | None = None) -> None:
    guard._atomic_write_json(path, payload, mode=mode)


def ensure_queue_dirs(queue_dir: Path = QUEUE_DIR) -> dict[str, Path]:
    dirs = {d: queue_dir / d for d in ("pending", "running", "done", "failed")}
    for p in dirs.values():
        p.mkdir(parents=True, exist_ok=True)
    return dirs


def _run_pg_cmd(cmd: list[str], *, timeout: int = 120, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
        start_new_session=True,
    )
    try:
        stdout, stderr = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, signal.SIGTERM)
        except (ProcessLookupError, PermissionError, OSError):
            proc.terminate()
        try:
            stdout, stderr = proc.communicate(timeout=3)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError, OSError):
                proc.kill()
            stdout, stderr = proc.communicate(timeout=3)
        raise subprocess.TimeoutExpired(cmd, timeout, output=stdout, stderr=stderr)
    return subprocess.CompletedProcess(cmd, proc.returncode, stdout, stderr)


def ssh_host(host: str, cmd: str, *, timeout: int = 120, check: bool = True) -> subprocess.CompletedProcess[str]:
    proc = _run_pg_cmd(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15", host, cmd], timeout=timeout)
    if check and proc.returncode != 0:
        raise RuntimeError(f"ssh {host} failed (rc={proc.returncode}): {cmd[:120]}\nSTDERR: {proc.stderr[-600:]}")
    return proc


def scp_from_host(host: str, remote_path: str, local_path: Path, timeout: int = 180) -> None:
    local_path.parent.mkdir(parents=True, exist_ok=True)
    proc = _run_pg_cmd(["scp", "-q", "-o", "BatchMode=yes", f"{host}:{remote_path}", str(local_path)], timeout=timeout)
    if proc.returncode != 0:
        raise RuntimeError(f"scp from {host} failed ({remote_path}): {proc.stderr[-400:]}")


def scp_to_host(host: str, local_path: Path, remote_path: str, timeout: int = 300) -> None:
    proc = _run_pg_cmd(["scp", "-q", "-o", "BatchMode=yes", str(local_path), f"{host}:{remote_path}"], timeout=timeout)
    if proc.returncode != 0:
        raise RuntimeError(f"scp to {host} failed ({local_path} -> {remote_path}): {proc.stderr[-400:]}")


def list_queue(queue_dir: Path = QUEUE_DIR) -> dict[str, list[str]]:
    dirs = ensure_queue_dirs(queue_dir)
    return {d: sorted(p.name for p in pdir.glob("*.json") if not p.name.startswith(".")) for d, pdir in dirs.items()}


def is_cooldown_error(err_text: str) -> bool:
    return bool(_COOLDOWN_ERROR_RE.search(err_text or ""))


def jax_cache_filename_for_tier(gpu_tier: str) -> str:
    tu = str(gpu_tier or "").strip().upper()
    if tu in AF3_BLOCKED_TIERS or tu not in JAX_CACHE_BY_TIER:
        raise ValueError(f"AF3 JAX cache disallowed/unsupported for GPU tier {tu!r} (allowed: {AF3_ALLOWED_TIERS})")
    return JAX_CACHE_BY_TIER[tu]


def jax_cache_dir_for_tier(gpu_tier: str) -> str:
    tu = str(gpu_tier or "").strip().upper()
    jax_cache_filename_for_tier(tu)
    return f"/content/jax_cache_{tu}"


def build_af3_env_prefix(gpu_tier: str, jax_cache_dir: str | None = None) -> str:
    tu = str(gpu_tier or "").strip().upper()
    cache_dir = jax_cache_dir or jax_cache_dir_for_tier(tu)
    if tu == "L4":
        mem_flags = "TF_FORCE_UNIFIED_MEMORY=true XLA_CLIENT_MEM_FRACTION=3.2"
    elif tu == "A100":
        mem_flags = "XLA_PYTHON_CLIENT_MEM_FRACTION=0.90"
    else:
        raise ValueError(f"AF3 execution disallowed on GPU tier {tu!r} (allowed: {AF3_ALLOWED_TIERS})")
    return (
        "env -u PYTHONPATH PATH=/usr/local/cuda/bin:$PATH MPLBACKEND=Agg PYTHONUNBUFFERED=1 "
        "XLA_FLAGS='--xla_gpu_enable_triton_gemm=false' "
        f"{mem_flags} JAX_COMPILATION_CACHE_DIR={shlex.quote(cache_dir)}"
    )


def task_fits_l4(task: dict[str, Any]) -> bool:
    est_vram = int(task.get("estimated_vram_mib") or 0)
    if est_vram <= 0:
        return True
    return (est_vram + L4_SAFETY_MARGIN_MIB) <= L4_VRAM_MIB


def task_allowed_on_tier(task: dict[str, Any], tier: str) -> tuple[bool, str]:
    tu = str(tier or "").strip().upper()
    if not tu:
        return False, "unknown empty GPU tier"
    if tu in FORBIDDEN_TIERS:
        return False, f"tier {tu} is globally forbidden"
    ttype = str(task.get("task_type") or "")
    if ttype == "af3_batch" and tu in AF3_BLOCKED_TIERS:
        return False, f"af3_batch is blocked on {tu} (Blackwell sm_120 incompatible with AF3 3.0.1)"
    allowed_tiers = task.get("allowed_colab_tiers")
    if allowed_tiers and tu not in [str(t).strip().upper() for t in allowed_tiers]:
        return False, f"tier {tu} not in allowed_colab_tiers {allowed_tiers}"
    if tu == "L4" and not task_fits_l4(task):
        return False, f"estimated_vram_mib exceeds L4 safe limit ({L4_VRAM_MIB - L4_SAFETY_MARGIN_MIB} MiB)"
    return True, "ok"


def claim_next_pending_task(slot_name: str, slot_tier: str, queue_dir: Path = QUEUE_DIR) -> dict[str, Any] | None:
    dirs = ensure_queue_dirs(queue_dir)
    lock_p = queue_dir / "colab_queue.lock"
    with lock_p.open("a+", encoding="utf-8") as lf:
        fcntl.flock(lf.fileno(), fcntl.LOCK_EX)
        cands: list[tuple[int, int, str, Path, dict[str, Any]]] = []
        for p in sorted(dirs["pending"].glob("*.json")):
            if p.name.startswith("."):
                continue
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if not isinstance(d, dict):
                continue
            ok, _ = task_allowed_on_tier(d, slot_tier)
            if not ok:
                continue
            t_rank = 0 if d.get("task_type") == "af3_batch" else 1
            cands.append((t_rank, int(d.get("priority", 50)), str(d.get("task_id", p.stem)), p, d))
        cands.sort(key=lambda x: (x[0], x[1], x[2]))
        for _, _, _, p, d in cands:
            dst = dirs["running"] / p.name
            d["claimed_by"] = slot_name
            d["claimed_tier"] = slot_tier
            d["claimed_utc"] = utc_now()
            atomic_write_json(dst, d)
            p.unlink(missing_ok=True)
            return d
    return None


def finish_task(task: dict[str, Any], status: str, summary: dict[str, Any], queue_dir: Path = QUEUE_DIR) -> None:
    if status not in ("done", "failed"):
        raise ValueError(f"Invalid status: {status}")
    dirs = ensure_queue_dirs(queue_dir)
    tid = str(task["task_id"])
    src = dirs["running"] / f"{tid}.json"
    dst = dirs[status] / f"{tid}.json"
    merged = {**task, "status": status, "finished_utc": utc_now(), "result": summary}
    atomic_write_json(dst, merged)
    src.unlink(missing_ok=True)


def load_owned_sessions() -> set[str]:
    if not OWNED_SESSIONS_JSON.exists():
        return set()
    try:
        data = json.loads(OWNED_SESSIONS_JSON.read_text(encoding="utf-8"))
        return set(data.get("owned_sessions") or [])
    except (OSError, ValueError):
        return set()


def save_owned_sessions(sessions: set[str]) -> None:
    atomic_write_json(OWNED_SESSIONS_JSON, {"updated_utc": utc_now(), "owned_sessions": sorted(sessions)})


def colab_cmd(args: list[str], *, timeout: int = 120, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    return _run_pg_cmd([str(COLAB_BIN), *args], timeout=timeout, env=env)


def colab_exec_py(session_name: str, py_code: str, *, timeout: int = 180) -> subprocess.CompletedProcess[str]:
    b64 = base64.b64encode(py_code.encode("utf-8")).decode("ascii")
    one_liner = f"import base64; exec(compile(base64.b64decode({b64!r}).decode('utf-8'), '<colab_exec>', 'exec'))"
    return colab_cmd(["exec", "-s", session_name, "--timeout", str(timeout), "python3", "-c", one_liner], timeout=timeout + 30)


def colab_list_sessions() -> list[dict[str, Any]] | None:
    proc = colab_cmd(["sessions"], timeout=45)
    if proc.returncode != 0:
        log_msg(f"WARNING: colab sessions failed rc={proc.returncode}: {proc.stderr[-300:]}")
        return None
    out: list[dict[str, Any]] = []
    for line in proc.stdout.splitlines():
        s = line.strip()
        if not s or s.startswith(("─", "│", "Name", "No active", "Active", "Session")):
            continue
        m = re.match(r"^\[([A-Za-z0-9._-]+)\]\s+", s) or re.match(r"^([A-Za-z0-9._-]+)\s+", s)
        if m:
            name = m.group(1)
            if name.lower() in ("colab", "no", "error", "traceback", "fetching"):
                continue
            tier = None
            for t in ("H100", "G4", "A100", "L4", "T4", "V6E1", "V5E1"):
                if re.search(rf"\b{t}\b", s, re.I):
                    tier = t.upper()
                    break
            if tier is None and re.search(r"RTX\s+PRO\s+6000|BLACKWELL", s, re.I):
                tier = "G4"
            m_sid = re.search(r"\b((?:gpu|tpu)-[A-Za-z0-9-]+)\b", s)
            sid = m_sid.group(1) if m_sid else name
            out.append({"name": name, "raw": s, "tier": tier, "session_id": sid})
    return out


def colab_query_usage() -> dict[str, Any]:
    proc = colab_cmd(["usage"], timeout=30)
    txt = proc.stdout + "\n" + proc.stderr
    bal = None
    rate = None
    m_b = re.search(r"Balance[:\s]+([0-9.]+)", txt, re.I)
    m_r = re.search(r"rate[:\s]+([0-9.]+)", txt, re.I)
    if m_b:
        bal = float(m_b.group(1))
    if m_r:
        rate = float(m_r.group(1))
    return {"balance_cu": bal, "usage_rate_cu_hr": rate, "ok": proc.returncode == 0}


def build_rfd4_warmup_script(access_token: str) -> str:
    tok_stage = guard.build_remote_token_stage_snippet(access_token, "/tmp/.gd_cache_token.json")
    strip_cmd = guard.build_noble_r2u_strip_cmd()
    return f"""
import json, os, pathlib, shutil, subprocess, sys, time
import requests

STATE = pathlib.Path("/content/.fleet_rfd4_warm_ok")
LOG = pathlib.Path("/content/logs/warmup_rfd4.log")
LOG.parent.mkdir(parents=True, exist_ok=True)
STAGE = pathlib.Path("/content/_cache_stage")
STAGE.mkdir(parents=True, exist_ok=True)
TOK_PATH = pathlib.Path("/tmp/.gd_cache_token.json")

def log(msg):
    line = f"[{{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}}] {{msg}}"
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as fh:
        fh.write(line + "\\n")

{tok_stage}

def get_folder_id(headers, name, parent_id=None):
    q = f"name='{{name}}' and mimeType='application/vnd.google-apps.folder' and trashed=false"
    if parent_id:
        q += f" and '{{parent_id}}' in parents"
    r = requests.get("https://www.googleapis.com/drive/v3/files", headers=headers, params={{"q": q, "fields": "files(id,name)"}}, timeout=30)
    r.raise_for_status()
    files = r.json().get("files") or []
    if not files:
        raise FileNotFoundError(f"Drive folder not found: {{name}}")
    return files[0]["id"]

def download_and_extract(headers, folder_id, filename):
    r = requests.get("https://www.googleapis.com/drive/v3/files", headers=headers, params={{"q": f"'{{folder_id}}' in parents and name='{{filename}}' and trashed=false", "fields": "files(id,name,size)"}}, timeout=30)
    r.raise_for_status()
    files = r.json().get("files") or []
    if not files:
        raise FileNotFoundError(f"Drive file not found: {{filename}}")
    fid = files[0]["id"]
    expected = int(files[0].get("size", 0))
    out_arc = STAGE / filename
    got = 0
    with requests.get(f"https://www.googleapis.com/drive/v3/files/{{fid}}?alt=media", headers=headers, stream=True, timeout=180) as dl:
        dl.raise_for_status()
        with out_arc.open("wb") as fh:
            for chunk in dl.iter_content(chunk_size=8 * 1024 * 1024):
                if chunk:
                    fh.write(chunk)
                    got += len(chunk)
    if expected and got != expected:
        raise RuntimeError(f"Size mismatch for {{filename}}: {{got}} != {{expected}}")
    tf = subprocess.run(["tar", "--zstd", "-tf", str(out_arc)], capture_output=True, text=True, timeout=120)
    first = (tf.stdout.splitlines()[0].strip().lstrip("./") if tf.stdout.splitlines() else "")
    dest = "/" if first.startswith(("content/", "opt/", "usr/", "data/", "root/", "tmp/")) else "/content"
    rc = subprocess.run(["tar", "--zstd", "-xf", str(out_arc), "-C", dest], check=False).returncode
    out_arc.unlink(missing_ok=True)
    if rc != 0:
        raise RuntimeError(f"tar extract failed rc={{rc}}")

try:
    if not shutil.which("zstd"):
        subprocess.run(["bash", "-lc", {strip_cmd!r}], check=False)
    headers = {{"Authorization": "Bearer " + str(json.loads(TOK_PATH.read_text())["access_token"])}}
    root_id = get_folder_id(headers, "af3_colab_cache")
    rfd4_id = get_folder_id(headers, "rfd4_cache", root_id)
    for fn in ("rfd4_env_py312.tar.zst", "rfd4_model.tar.zst", "rfd4_repo.tar.zst"):
        download_and_extract(headers, rfd4_id, fn)
finally:
    TOK_PATH.unlink(missing_ok=True)

rfd4_bin = None
for cand in ("/content/rfd4_env_py312/bin/rfd4-generate", "/content/rfd4_env/bin/rfd4-generate", "/opt/rfd4_env/bin/rfd4-generate"):
    if pathlib.Path(cand).exists():
        rfd4_bin = cand
        break
if not rfd4_bin:
    for p in pathlib.Path("/content").rglob("rfd4-generate"):
        if p.is_file():
            rfd4_bin = str(p)
            break
rfd4_py = str(pathlib.Path(rfd4_bin).parent / "python") if rfd4_bin else None
model_dir = None
for p in sorted(pathlib.Path("/content").rglob("*.safetensors")):
    model_dir = str(p.parent)
    break
repo_dir = next((str(p) for p in pathlib.Path("/content").rglob("rfproteina") if p.is_dir() and (p / "__init__.py").exists()), None)
info = {{"ok": bool(rfd4_bin and rfd4_py and model_dir), "rfd4_bin": rfd4_bin, "rfd4_py": rfd4_py, "model_dir": model_dir, "repo_dir": repo_dir}}
if not info["ok"]:
    raise RuntimeError("RFD4 warmup discovery failed: " + json.dumps(info))
STATE.write_text(json.dumps(info, indent=2) + "\\n", encoding="utf-8")
"""


def load_tier_cooldowns(path: Path = COOLDOWNS_JSON) -> dict[str, float]:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    now = time.time()
    raw = data.get("cooldowns") if isinstance(data, dict) else None
    if not isinstance(raw, dict):
        return {}
    out: dict[str, float] = {}
    for k, v in raw.items():
        try:
            ts = float(v)
        except (TypeError, ValueError):
            continue
        if ts > now:
            out[str(k).upper()] = ts
    return out


def save_tier_cooldowns(cooldowns: dict[str, float], path: Path = COOLDOWNS_JSON) -> None:
    now = time.time()
    live = {str(k).upper(): float(v) for k, v in cooldowns.items() if float(v) > now}
    atomic_write_json(path, {"updated_utc": utc_now(), "cooldowns": live})


def build_af3_warmup_script(access_token: str, gpu_tier: str) -> str:
    tu = str(gpu_tier or "").strip().upper()
    cache_filename = jax_cache_filename_for_tier(tu)
    jax_cache_dir = jax_cache_dir_for_tier(tu)
    if tu != "A100" and "A100" in cache_filename:
        raise ValueError(f"Refusing mismatched cache {cache_filename!r} for tier {tu!r}")
    tok_stage = guard.build_remote_token_stage_snippet(access_token, "/tmp/.gd_cache_token.json")
    strip_cmd = guard.build_noble_r2u_strip_cmd()
    return f"""
import json, os, pathlib, random, shutil, subprocess, sys, time
import requests

GPU_TIER = {tu!r}
CACHE_FILENAME = {cache_filename!r}
JAX_CACHE_DIR = {jax_cache_dir!r}
STATE = pathlib.Path("/content/.fleet_af3_warm_ok")
LOG = pathlib.Path("/content/logs/warmup_af3.log")
LOG.parent.mkdir(parents=True, exist_ok=True)
STAGE = pathlib.Path("/content/_cache_stage")
STAGE.mkdir(parents=True, exist_ok=True)
TOK_PATH = pathlib.Path("/tmp/.gd_cache_token.json")

def log(msg):
    line = f"[{{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}}] {{msg}}"
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as fh:
        fh.write(line + "\\n")

{tok_stage}

def req_with_retry(url, headers, params=None, stream=False, timeout=180, max_attempts=6):
    last_exc = None
    for attempt in range(1, max_attempts + 1):
        try:
            r = requests.get(url, headers=headers, params=params, stream=stream, timeout=timeout)
            if r.status_code in (403, 429, 500, 502, 503, 504) and attempt < max_attempts:
                time.sleep(min(60.0, (2.0 ** attempt) + random.uniform(0.5, 2.5)))
                continue
            r.raise_for_status()
            return r
        except Exception as exc:
            last_exc = exc
            if attempt >= max_attempts:
                raise
            time.sleep(min(60.0, (2.0 ** attempt) + random.uniform(0.5, 2.5)))
    raise RuntimeError(f"Drive request failed: {{last_exc}}")

def get_folder_id(headers, name):
    r = req_with_retry("https://www.googleapis.com/drive/v3/files", headers=headers, params={{"q": f"name='{{name}}' and mimeType='application/vnd.google-apps.folder' and trashed=false", "fields": "files(id,name)"}}, timeout=30)
    files = r.json().get("files") or []
    if not files:
        raise FileNotFoundError(f"Drive folder not found: {{name}}")
    return files[0]["id"]

def list_folder_files(headers, folder_id):
    out = {{}}
    pt = None
    while True:
        params = {{"q": f"'{{folder_id}}' in parents and trashed=false", "fields": "nextPageToken,files(id,name,size)", "pageSize": 100}}
        if pt:
            params["pageToken"] = pt
        data = req_with_retry("https://www.googleapis.com/drive/v3/files", headers=headers, params=params, timeout=30).json()
        for f in data.get("files") or []:
            out[f["name"]] = f
        pt = data.get("nextPageToken")
        if not pt:
            break
    return out

def dl_file(headers, meta, out_path):
    fid = meta["id"]
    expected = int(meta.get("size", 0))
    got = 0
    with req_with_retry(f"https://www.googleapis.com/drive/v3/files/{{fid}}?alt=media", headers=headers, stream=True, timeout=240) as dl:
        with out_path.open("wb") as fh:
            for chunk in dl.iter_content(chunk_size=8 * 1024 * 1024):
                if chunk:
                    fh.write(chunk)
                    got += len(chunk)
    if expected and got != expected:
        raise RuntimeError(f"Size mismatch for {{meta['name']}}: {{got}} != {{expected}}")

mdir = pathlib.Path("/content/af3_models")
mdir.mkdir(parents=True, exist_ok=True)
jdir = pathlib.Path(JAX_CACHE_DIR)
jdir.mkdir(parents=True, exist_ok=True)
jmeta_path = jdir / ".tier_meta.json"
jmeta = None
if jmeta_path.exists():
    try:
        jmeta = json.loads(jmeta_path.read_text(encoding="utf-8"))
    except Exception:
        jmeta = None
if jmeta is not None and str(jmeta.get("gpu_tier") or "").upper() != GPU_TIER:
    log(f"Clearing mismatched JAX cache in {{jdir}} (found {{jmeta.get('gpu_tier')}}, want {{GPU_TIER}})")
    shutil.rmtree(jdir, ignore_errors=True)
    jdir.mkdir(parents=True, exist_ok=True)
    jmeta = None

need_env = not (pathlib.Path("/content/af3_env/bin/python").exists() and pathlib.Path("/content/af3_env/run_alphafold.py").exists())
need_bin = not ((mdir / "af3.bin").exists() and (mdir / "af3.bin").stat().st_size > 1_000_000_000)
need_jax = jmeta is None
jax_cache_used = jmeta.get("jax_cache_file") if isinstance(jmeta, dict) else None

try:
    if need_env or need_bin or need_jax:
        if not shutil.which("zstd"):
            subprocess.run(["bash", "-lc", {strip_cmd!r}], check=False)
        headers = {{"Authorization": "Bearer " + str(json.loads(TOK_PATH.read_text())["access_token"])}}
        fmap = list_folder_files(headers, get_folder_id(headers, "af3_colab_cache"))
        if need_env:
            arc = STAGE / "af3_env_py311.tar.zst"
            dl_file(headers, fmap["af3_env_py311.tar.zst"], arc)
            tf = subprocess.run(["tar", "--zstd", "-tf", str(arc)], capture_output=True, text=True, timeout=120)
            first = (tf.stdout.splitlines()[0].strip().lstrip("./") if tf.stdout.splitlines() else "")
            dest = "/" if first.startswith(("content/", "opt/", "usr/", "data/")) else "/content"
            subprocess.run(["tar", "--zstd", "-xf", str(arc), "-C", dest], check=True)
            arc.unlink(missing_ok=True)
        if need_bin:
            af3z = STAGE / "af3.bin.zst"
            dl_file(headers, fmap["af3.bin.zst"], af3z)
            subprocess.run(["zstd", "-d", "-f", str(af3z), "-o", str(mdir / "af3.bin")], check=True)
            af3z.unlink(missing_ok=True)
        if need_jax:
            if CACHE_FILENAME in fmap:
                jc = STAGE / CACHE_FILENAME
                dl_file(headers, fmap[CACHE_FILENAME], jc)
                subprocess.run(["tar", "--zstd", "-xf", str(jc), "-C", str(jdir)], check=True)
                jc.unlink(missing_ok=True)
                jax_cache_used = CACHE_FILENAME
                log(f"Hydrated tier-matched JAX cache {{CACHE_FILENAME}} into {{jdir}}")
            else:
                jax_cache_used = None
                log(f"Tier JAX cache {{CACHE_FILENAME}} absent on Drive; building JAX cache on-VM in {{jdir}} (never pulling mismatched cache)")
            jmeta_path.write_text(json.dumps({{"gpu_tier": GPU_TIER, "jax_cache_file": jax_cache_used}}, indent=2) + "\\n", encoding="utf-8")
finally:
    TOK_PATH.unlink(missing_ok=True)

af3_py = "/content/af3_env/bin/python" if pathlib.Path("/content/af3_env/bin/python").exists() else None
af3_script = "/content/af3_env/run_alphafold.py" if pathlib.Path("/content/af3_env/run_alphafold.py").exists() else None
info = {{
    "ok": bool(af3_py and af3_script and (mdir / "af3.bin").exists()),
    "gpu_tier": GPU_TIER,
    "af3_py": af3_py,
    "af3_script": af3_script,
    "model_dir": str(mdir),
    "jax_cache_dir": str(jdir),
    "jax_cache_file": jax_cache_used,
}}
if not info["ok"]:
    raise RuntimeError("AF3 warmup failed: " + json.dumps(info))
STATE.write_text(json.dumps(info, indent=2) + "\\n", encoding="utf-8")
"""


@dataclasses.dataclass
class SlotState:
    slot_name: str
    state: str = "EMPTY"
    session_id: str | None = None
    gpu_tier: str = ""
    gpu_name: str = ""
    current_job_id: str | None = None
    current_project: str | None = None
    current_task_type: str | None = None
    rfd4_warm: bool = False
    af3_warm: bool = False
    idle_since: float | None = None
    progress: str = ""
    completed_tasks: int = 0
    failed_tasks: int = 0
    last_error: str | None = None
    updated_utc: str = dataclasses.field(default_factory=utc_now)


class GlobalColabPoolManager:
    def __init__(
        self,
        max_slots: int = 2,
        alloc_gpu_tiers: tuple[str, ...] = ("G4", "A100", "L4"),
        queue_dir: Path = QUEUE_DIR,
        cooldowns_path: Path = COOLDOWNS_JSON,
    ) -> None:
        guard.assert_persistent_keep_warm(False)
        for t in alloc_gpu_tiers:
            if t.upper() in FORBIDDEN_TIERS:
                raise ValueError(f"Forbidden GPU tier requested: {t}")
        self.max_slots = max_slots
        self.alloc_gpu_tiers = tuple(t.upper() for t in alloc_gpu_tiers)
        self.queue_dir = queue_dir
        self.cooldowns_path = cooldowns_path
        self.auto_stop_on_idle = False
        self.owned_sessions: set[str] = load_owned_sessions()
        self.alloc_lock = threading.Lock()
        self.in_flight_alloc = 0
        self.tier_cooldowns: dict[str, float] = load_tier_cooldowns(self.cooldowns_path)
        self.slots: dict[str, SlotState] = {
            f"{SESSION_PREFIX}{i}": SlotState(slot_name=f"{SESSION_PREFIX}{i}")
            for i in range(1, max_slots + 1)
        }
        self.ka_mgr = guard.KeepaliveManager(COLAB_BIN, COLAB_CONFIG, STATE_DIR, rotate_sec=guard.KEEPALIVE_ROTATE_SEC)
        self.last_usage: dict[str, Any] = {"balance_cu": None, "usage_rate_cu_hr": 0.0}
        self._usage_ts = 0.0
        self._lock = threading.Lock()
        self._status_lock = threading.Lock()
        self._ka_lock = threading.Lock()

    def record_tier_cooldown(self, tier: str, reason: str = "", *, duration_s: float = TIER_COOLDOWN_S, now: float | None = None) -> float:
        tu = str(tier or "").strip().upper()
        ts_now = time.time() if now is None else float(now)
        until = ts_now + float(duration_s)
        with self._lock:
            self.tier_cooldowns[tu] = max(self.tier_cooldowns.get(tu, 0.0), until)
            snap = dict(self.tier_cooldowns)
        save_tier_cooldowns(snap, self.cooldowns_path)
        emit_event("TIER_COOLDOWN", tier=tu, duration_s=float(duration_s), reason=reason[:200])
        return until

    def clear_tier_cooldown(self, tier: str) -> None:
        tu = str(tier or "").strip().upper()
        with self._lock:
            changed = self.tier_cooldowns.pop(tu, None) is not None
            snap = dict(self.tier_cooldowns)
        if changed:
            save_tier_cooldowns(snap, self.cooldowns_path)

    def tier_cooldown_remaining(self, tier: str, now: float | None = None) -> float:
        tu = str(tier or "").strip().upper()
        ts_now = time.time() if now is None else float(now)
        with self._lock:
            until = float(self.tier_cooldowns.get(tu, 0.0))
        return max(0.0, until - ts_now)

    def _set_slot(self, sname: str, **kwargs: Any) -> None:
        with self._lock:
            st = self.slots[sname]
            for k, v in kwargs.items():
                setattr(st, k, v)
            st.updated_utc = utc_now()

    def _pending_tasks(self) -> list[dict[str, Any]]:
        dirs = ensure_queue_dirs(self.queue_dir)
        out: list[dict[str, Any]] = []
        for p in sorted(dirs["pending"].glob("*.json")):
            if p.name.startswith("."):
                continue
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(d, dict):
                    out.append(d)
            except (OSError, ValueError):
                continue
        return out

    def reconcile_stale_running(self) -> None:
        dirs = ensure_queue_dirs(self.queue_dir)
        for p in sorted(dirs["running"].glob("*.json")):
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if d.get("transfer_pending"):
                continue
            d["requeued_from_stale_running"] = True
            d.pop("claimed_by", None)
            d.pop("claimed_utc", None)
            atomic_write_json(dirs["pending"] / p.name, d)
            p.unlink(missing_ok=True)
            log_msg(f"Reconciled stale running task back to pending/: {p.name}")

    def write_status(self) -> None:
        if not self._status_lock.acquire(blocking=False):
            return
        try:
            now = time.time()
            if now - self._usage_ts > 60:
                self._usage_ts = now
                try:
                    self.last_usage = colab_query_usage()
                except Exception:
                    pass
            q = list_queue(self.queue_dir)
            q_counts = {k: len(v) for k, v in q.items()}
            active_slots: list[dict[str, Any]] = []
            inactive_slots: list[dict[str, Any]] = []
            cu_rate = 0.0
            with self._lock:
                for sname, st in sorted(self.slots.items()):
                    idle_s = round(max(0.0, now - st.idle_since), 1) if (st.state == "IDLE" and st.idle_since) else 0.0
                    has_vm = (st.state not in ("EMPTY", "ALLOCATING")) and bool(st.session_id)
                    entry = {
                        "slot_name": st.slot_name,
                        "state": st.state,
                        "session_id": st.session_id,
                        "gpu_tier": st.gpu_tier,
                        "gpu_name": st.gpu_name,
                        "current_job_id": st.current_job_id,
                        "current_project": st.current_project,
                        "current_task_type": st.current_task_type,
                        "idle_s": idle_s,
                        "progress": st.progress,
                        "completed_tasks": st.completed_tasks,
                        "failed_tasks": st.failed_tasks,
                        "last_error": st.last_error,
                        "updated_utc": st.updated_utc,
                    }
                    if has_vm:
                        active_slots.append(entry)
                        cu_rate += CU_RATE_BY_TIER.get(st.gpu_tier, 0.0)
                    else:
                        inactive_slots.append(entry)
                unavail = sorted(t for t, ts in self.tier_cooldowns.items() if ts > now)
                cooldown_rem = {t: int(math.ceil(ts - now)) for t, ts in sorted(self.tier_cooldowns.items()) if ts > now}
            payload = {
                "updated_utc": utc_now(),
                "daemon_pid": os.getpid(),
                "keep_alive": True,
                "auto_stop_on_idle": False,
                "max_slots": self.max_slots,
                "alloc_gpu_tiers": list(self.alloc_gpu_tiers),
                "forbidden_tiers": sorted(FORBIDDEN_TIERS),
                "af3_blocked_tiers": sorted(AF3_BLOCKED_TIERS),
                "unavailable_tiers": unavail,
                "tier_cooldown_remaining_s": cooldown_rem,
                "active_vms": [s["slot_name"] for s in active_slots],
                "pending": q_counts.get("pending", 0),
                "running": q_counts.get("running", 0),
                "done": q_counts.get("done", 0),
                "failed": q_counts.get("failed", 0),
                "queue_counts": q_counts,
                "cu_rate": round(cu_rate, 2),
                "balance_cu": self.last_usage.get("balance_cu"),
                "active_slots": active_slots,
                "inactive_slots": inactive_slots,
                "state": "ACTIVE",
            }
            atomic_write_json(STATUS_JSON, payload)
        finally:
            self._status_lock.release()

    def _desired_tiers_for_pending(self, pending: list[dict[str, Any]]) -> list[tuple[str, bool]]:
        af3_tasks = [t for t in pending if t.get("task_type") == "af3_batch"]
        if af3_tasks:
            # AF3 3.0.1 is strictly blocked on G4 (Blackwell sm_120) and globally forbidden on T4/H100.
            pref_l4 = any(
                str(t.get("preferred_colab_tier") or "").upper() == "L4" and task_fits_l4(t)
                for t in af3_tasks
            )
            order = ("L4", "A100") if pref_l4 else ("A100", "L4")
            tiers: list[tuple[str, bool]] = []
            for t in order:
                if t not in self.alloc_gpu_tiers or t in AF3_BLOCKED_TIERS:
                    continue
                if not any(task_allowed_on_tier(task, t)[0] for task in af3_tasks):
                    continue
                tiers.append((t, False))
                if t == "A100":
                    tiers.append(("A100", True))
            return tiers

        has_md = any(t.get("task_type") == "md_batch" for t in pending)
        has_l4_fit = any(task_fits_l4(t) for t in pending)
        pref_l4 = any(str(t.get("preferred_colab_tier") or "").upper() == "L4" for t in pending)
        tiers = []
        if has_md or pref_l4:
            for t in ("L4", "G4", "A100"):
                if t in self.alloc_gpu_tiers and t not in FORBIDDEN_TIERS:
                    if any(task_allowed_on_tier(task, t)[0] for task in pending):
                        tiers.append((t, False))
            return tiers
        # Non-AF3 / non-MD: try G4 / A100 first, then fall back to L4 ONLY if pending jobs fit L4 VRAM with margin!
        for t in self.alloc_gpu_tiers:
            tu = t.upper()
            if tu in FORBIDDEN_TIERS or tu == "L4":
                continue
            if any(task_allowed_on_tier(task, tu)[0] for task in pending):
                tiers.append((tu, False))
                if tu == "A100":
                    tiers.append(("A100", True))
        if has_l4_fit and "L4" in self.alloc_gpu_tiers and "L4" not in FORBIDDEN_TIERS:
            if any(task_allowed_on_tier(task, "L4")[0] for task in pending):
                tiers.append(("L4", False))
        return tiers

    def ensure_session_live(self, sname: str) -> bool:
        guard.assert_persistent_keep_warm(self.auto_stop_on_idle)
        live_list = colab_list_sessions()
        if live_list is None:
            with self._lock:
                return bool(self.slots[sname].session_id)
        live = {s["name"]: s for s in live_list}
        with self._lock:
            is_owned = guard.is_owned_session(sname, self.owned_sessions, prefix=SESSION_PREFIX, colab_config=COLAB_CONFIG)
        if sname in live and is_owned:
            live_tier = live[sname].get("tier")
            with self._lock:
                cur_tier = self.slots[sname].gpu_tier
            self._set_slot(sname, gpu_tier=(live_tier or cur_tier or ""), session_id=live[sname].get("session_id") or sname)
            return True

        self._set_slot(sname, session_id=None)
        pending = self._pending_tasks()
        if not pending:
            self._set_slot(sname, state="EMPTY", session_id=None, progress="No pending tasks; skipping new alloc")
            return False

        with self.alloc_lock:
            if not guard.can_launch_serialized_alloc(self.in_flight_alloc, max_in_flight=1):
                return False
            self.in_flight_alloc += 1
        try:
            env = guard.build_alloc_env(retries=1, retry_backoff=2)
            attempts = self._desired_tiers_for_pending(pending)
            if not attempts:
                self._set_slot(sname, state="EMPTY", session_id=None, progress="No eligible GPU tiers for pending tasks")
                return False
            last_err = ""
            skipped_cooldowns: list[tuple[str, int]] = []
            for tier, high_mem in attempts:
                tu = tier.upper()
                if tu in FORBIDDEN_TIERS:
                    log_msg(f"[{sname}] Refusing forbidden tier {tu}")
                    continue
                rem = self.tier_cooldown_remaining(tu)
                if rem > 0.0:
                    rem_i = int(math.ceil(rem))
                    skipped_cooldowns.append((tu, rem_i))
                    log_msg(f"[{sname}] Skipping {tu}{' --high-mem' if high_mem else ''}: cooldown active ({rem_i}s remaining)")
                    emit_event("ALLOC_SKIPPED_COOLDOWN", slot=sname, tier=tu, high_mem=high_mem, remaining_s=rem_i)
                    continue
                label = f"{tu} --high-mem" if high_mem else tu
                self._set_slot(sname, state="ALLOCATING", session_id=None, progress=f"Allocating {label}...")
                self.write_status()
                cmd_args = ["new", "--session", sname, "--gpu", tu] + (["--high-mem"] if high_mem else [])
                proc = colab_cmd(cmd_args, timeout=180, env=env)
                if proc.returncode == 0:
                    with self._lock:
                        self.owned_sessions.add(sname)
                        owned_snap = set(self.owned_sessions)
                    self.clear_tier_cooldown(tu)
                    save_owned_sessions(owned_snap)
                    self._set_slot(sname, state="HYDRATING", session_id=sname, gpu_tier=tu, last_error=None, progress=f"Allocated ({label})")
                    emit_event("ALLOC_OK", slot=sname, tier=tu, high_mem=high_mem)
                    return True
                last_err = (proc.stderr or proc.stdout).strip()[-400:]
                if is_cooldown_error(last_err):
                    self.record_tier_cooldown(tu, last_err, duration_s=TIER_COOLDOWN_S)
                    log_msg(f"[{sname}] Recorded {int(TIER_COOLDOWN_S)}s cooldown for tier {tu}")
                log_msg(f"[{sname}] Alloc {label} failed: {last_err}")
                emit_event("ALLOC_FAILED", slot=sname, tier=tu, high_mem=high_mem, error=last_err)
            if not last_err and skipped_cooldowns:
                soonest_t, soonest_s = min(skipped_cooldowns, key=lambda x: x[1])
                self._set_slot(sname, state="EMPTY", session_id=None, progress=f"All eligible tiers in cooldown (next: {soonest_t} in {soonest_s}s)")
            else:
                self._set_slot(sname, state="EMPTY", session_id=None, last_error=last_err, progress=f"alloc failed: {last_err[:80]}")
            return False
        finally:
            with self.alloc_lock:
                self.in_flight_alloc = max(0, self.in_flight_alloc - 1)

    def _upload_file_chunked(self, sname: str, local_path: Path, remote_path: str) -> None:
        size = local_path.stat().st_size
        local_sha = hashlib.sha256(local_path.read_bytes()).hexdigest()
        if size <= UPLOAD_CHUNK_BYTES:
            up = colab_cmd(["upload", "-s", sname, str(local_path), remote_path], timeout=180)
            if up.returncode != 0:
                raise RuntimeError(f"upload failed: {up.stderr[-200:]}")
            return
        STAGING_DIR.mkdir(parents=True, exist_ok=True)
        part_prefix = STAGING_DIR / f".up_{uuid.uuid4().hex[:8]}_{local_path.name}"
        remote_part_dir = f"{remote_path}.parts_{uuid.uuid4().hex[:8]}"
        local_parts: list[Path] = []
        try:
            with local_path.open("rb") as src:
                idx = 0
                while True:
                    chunk = src.read(UPLOAD_CHUNK_BYTES)
                    if not chunk:
                        break
                    pp = Path(f"{part_prefix}.part_{idx:04d}")
                    pp.write_bytes(chunk)
                    local_parts.append(pp)
                    idx += 1
            colab_exec_py(sname, f"import pathlib, shutil; p=pathlib.Path({remote_part_dir!r}); shutil.rmtree(p, ignore_errors=True); p.mkdir(parents=True, exist_ok=True)", timeout=30)
            for pp in local_parts:
                up = colab_cmd(["upload", "-s", sname, str(pp), f"{remote_part_dir}/{pp.name}"], timeout=180)
                if up.returncode != 0:
                    raise RuntimeError(f"chunk upload failed ({pp.name}): {up.stderr[-200:]}")
            join_py = (
                "import hashlib, pathlib\n"
                f"pdir = pathlib.Path({remote_part_dir!r})\n"
                f"out = pathlib.Path({remote_path!r})\n"
                "out.parent.mkdir(parents=True, exist_ok=True)\n"
                "h = hashlib.sha256()\n"
                "got = 0\n"
                "with out.open('wb') as dst:\n"
                "    for pp in sorted(pdir.glob('*.part_*')):\n"
                "        b = pp.read_bytes()\n"
                "        dst.write(b)\n"
                "        h.update(b)\n"
                "        got += len(b)\n"
                f"if got != {size} or h.hexdigest() != {local_sha!r}:\n"
                f"    raise RuntimeError(f'chunk join mismatch: got={{got}} exp={size} sha={{h.hexdigest()}}')\n"
            )
            res = colab_exec_py(sname, join_py, timeout=120)
            if res.returncode != 0:
                raise RuntimeError(f"remote chunk join failed: {(res.stderr or res.stdout)[-300:]}")
        finally:
            for pp in local_parts:
                pp.unlink(missing_ok=True)
            colab_exec_py(sname, f"import shutil; shutil.rmtree({remote_part_dir!r}, ignore_errors=True)", timeout=30)

    def _download_file_chunked(self, sname: str, remote_path: str, local_path: Path) -> None:
        local_path.parent.mkdir(parents=True, exist_ok=True)
        probe = colab_exec_py(
            sname,
            f"import hashlib, json, pathlib\np=pathlib.Path({remote_path!r})\nif not p.is_file(): raise FileNotFoundError(str(p))\nh=hashlib.sha256()\nwith p.open('rb') as f:\n    for b in iter(lambda: f.read(1048576), b''): h.update(b)\nprint('META:' + json.dumps({{'size': p.stat().st_size, 'sha256': h.hexdigest()}}))",
            timeout=90,
        )
        if probe.returncode != 0:
            raise RuntimeError(f"remote stat failed for {remote_path}: {(probe.stderr or probe.stdout)[-200:]}")
        meta_line = next((ln[5:].strip() for ln in probe.stdout.splitlines() if ln.startswith("META:")), "")
        if not meta_line:
            raise RuntimeError(f"remote stat returned no META for {remote_path}")
        meta = json.loads(meta_line)
        size = int(meta["size"])
        exp_sha = str(meta["sha256"])
        if size <= DOWNLOAD_CHUNK_BYTES:
            dl = colab_cmd(["download", "-s", sname, remote_path, str(local_path)], timeout=300)
            if dl.returncode != 0:
                raise RuntimeError(f"download failed: {dl.stderr[-200:]}")
            got_sha = hashlib.sha256(local_path.read_bytes()).hexdigest()
            if local_path.stat().st_size != size or got_sha != exp_sha:
                raise RuntimeError(f"download integrity mismatch for {remote_path}: {local_path.stat().st_size}!={size} or sha mismatch")
            return
        remote_part_dir = f"{remote_path}.parts_{uuid.uuid4().hex[:8]}"
        local_parts: list[Path] = []
        STAGING_DIR.mkdir(parents=True, exist_ok=True)
        try:
            split_py = (
                "import json, pathlib, shutil\n"
                f"src = pathlib.Path({remote_path!r})\n"
                f"pdir = pathlib.Path({remote_part_dir!r})\n"
                "shutil.rmtree(pdir, ignore_errors=True); pdir.mkdir(parents=True, exist_ok=True)\n"
                "names = []\n"
                "with src.open('rb') as f:\n"
                "    i = 0\n"
                "    while True:\n"
                f"        b = f.read({DOWNLOAD_CHUNK_BYTES})\n"
                "        if not b: break\n"
                "        nm = f'part_{i:04d}'\n"
                "        (pdir / nm).write_bytes(b)\n"
                "        names.append(nm)\n"
                "        i += 1\n"
                "print('PARTS:' + json.dumps(names))\n"
            )
            sp = colab_exec_py(sname, split_py, timeout=180)
            if sp.returncode != 0:
                raise RuntimeError(f"remote split failed: {(sp.stderr or sp.stdout)[-200:]}")
            parts_line = next((ln[6:].strip() for ln in sp.stdout.splitlines() if ln.startswith("PARTS:")), "")
            if not parts_line:
                raise RuntimeError("remote split returned no PARTS list")
            part_names = json.loads(parts_line)
            part_prefix = STAGING_DIR / f".dl_{uuid.uuid4().hex[:8]}_{local_path.name}"
            for nm in part_names:
                lp = Path(f"{part_prefix}.{nm}")
                local_parts.append(lp)
                dl = colab_cmd(["download", "-s", sname, f"{remote_part_dir}/{nm}", str(lp)], timeout=180)
                if dl.returncode != 0:
                    raise RuntimeError(f"chunk download failed ({nm}): {dl.stderr[-200:]}")
            h = hashlib.sha256()
            got = 0
            with local_path.open("wb") as dst:
                for lp in local_parts:
                    b = lp.read_bytes()
                    dst.write(b)
                    h.update(b)
                    got += len(b)
            if got != size or h.hexdigest() != exp_sha:
                local_path.unlink(missing_ok=True)
                raise RuntimeError(f"download chunk join mismatch: got={got} exp={size} sha={h.hexdigest()}")
        finally:
            for lp in local_parts:
                lp.unlink(missing_ok=True)
            colab_exec_py(sname, f"import shutil; shutil.rmtree({remote_part_dir!r}, ignore_errors=True)", timeout=30)

    def _hydrate_af3(self, sname: str, gpu_tier: str | None = None) -> dict[str, Any]:
        with self._lock:
            slot_tier = self.slots[sname].gpu_tier
        tier = str(gpu_tier or slot_tier or "").strip().upper()
        expected_cache_dir = jax_cache_dir_for_tier(tier)
        probe = colab_exec_py(sname, "import json, pathlib; p=pathlib.Path('/content/.fleet_af3_warm_ok'); print('WARM:' + (p.read_text() if p.exists() else 'null'))", timeout=60)
        for ln in probe.stdout.splitlines():
            if ln.startswith("WARM:") and ln[5:].strip() != "null":
                warm = json.loads(ln[5:].strip())
                if (
                    isinstance(warm, dict)
                    and warm.get("ok")
                    and str(warm.get("gpu_tier") or "").upper() == tier
                    and str(warm.get("jax_cache_dir") or "") == expected_cache_dir
                    and (tier == "A100" or "A100" not in str(warm.get("jax_cache_file") or ""))
                ):
                    return warm
                log_msg(f"[{sname}] Re-hydrating AF3 warm state for tier {tier} (previous meta mismatched: {warm})")
        tok = guard.mint_drive_access_token(RCLONE_CONF, "gdrive", refresh_via_rclone=True)
        code = build_af3_warmup_script(tok, tier)
        w_b64 = base64.b64encode(code.encode("utf-8")).decode("ascii")
        launch = (
            "import base64, pathlib, subprocess\n"
            "pathlib.Path('/content/logs').mkdir(parents=True, exist_ok=True)\n"
            f"pathlib.Path('/content/_run_warmup_af3.py').write_bytes(base64.b64decode({w_b64!r}))\n"
            "pathlib.Path('/content/logs/warmup_af3.rc').unlink(missing_ok=True)\n"
            "subprocess.Popen(['bash', '-lc', 'python3 -u /content/_run_warmup_af3.py >> /content/logs/warmup_af3.log 2>&1; echo $? > /content/logs/warmup_af3.rc'], start_new_session=True, close_fds=True)\n"
        )
        colab_exec_py(sname, launch, timeout=60)
        t0 = time.time()
        while not _STOP_EVENT.is_set() and (time.time() - t0) < 900:
            time.sleep(15)
            with self._ka_lock:
                self.ka_mgr.ensure(sname, sname, slot_state="HYDRATING")
            res = colab_exec_py(sname, "import pathlib; rc=pathlib.Path('/content/logs/warmup_af3.rc'); print('RC:' + (rc.read_text().strip() if rc.exists() else 'RUNNING'))", timeout=45)
            rc_line = next((l[3:].strip() for l in res.stdout.splitlines() if l.startswith("RC:")), "RUNNING")
            if rc_line != "RUNNING":
                if rc_line != "0":
                    raise RuntimeError(f"AF3 warmup failed rc={rc_line}")
                p2 = colab_exec_py(sname, "import pathlib; print('WARM:' + pathlib.Path('/content/.fleet_af3_warm_ok').read_text())", timeout=45)
                for ln in p2.stdout.splitlines():
                    if ln.startswith("WARM:"):
                        return json.loads(ln[5:].strip())
        raise RuntimeError("AF3 warmup timed out")

    def _run_af3_task(self, sname: str, task: dict[str, Any]) -> None:
        tid = str(task["task_id"])
        with self._lock:
            slot_tier = str(self.slots[sname].gpu_tier or "").strip().upper()
        ok, reason = task_allowed_on_tier(task, slot_tier)
        if not ok:
            raise RuntimeError(f"Refusing af3_batch {tid} on {sname} ({slot_tier}): {reason}")
        whost = str(task.get("work_host") or "work")
        in_dir = str(task["work_input_dir"])
        out_work = str(task["work_output_dir"])
        af3_info = self._hydrate_af3(sname, gpu_tier=slot_tier)
        env_prefix = build_af3_env_prefix(slot_tier, af3_info["jax_cache_dir"])
        local_in_tar = STAGING_DIR / f"{tid}_in.tar.zst"
        local_out_tar = STAGING_DIR / f"{tid}_out.tar.zst"
        try:
            ssh_host(whost, f"tar --zstd -cf /tmp/{shlex.quote(tid)}_in.tar.zst -C {shlex.quote(in_dir)} .", timeout=120)
            scp_from_host(whost, f"/tmp/{tid}_in.tar.zst", local_in_tar, timeout=180)
            ssh_host(whost, f"rm -f /tmp/{shlex.quote(tid)}_in.tar.zst", timeout=30, check=False)
            colab_exec_py(sname, f"import pathlib, shutil\nfor d in ({('/content/af3_in/'+tid)!r},{('/content/af3_out/'+tid)!r}):\n    shutil.rmtree(d, ignore_errors=True)\n    pathlib.Path(d).mkdir(parents=True, exist_ok=True)", timeout=30)
            self._upload_file_chunked(sname, local_in_tar, f"/content/af3_in/{tid}_in.tar.zst")
        finally:
            local_in_tar.unlink(missing_ok=True)
        colab_exec_py(sname, f"import pathlib, subprocess; subprocess.run(['tar','--zstd','-xf',{('/content/af3_in/'+tid+'_in.tar.zst')!r},'-C',{('/content/af3_in/'+tid)!r}], check=True); pathlib.Path({('/content/af3_in/'+tid+'_in.tar.zst')!r}).unlink(missing_ok=True)", timeout=60)
        rc_path = f"/content/logs/{tid}.rc"
        log_path = f"/content/logs/{tid}.log"
        extra = " ".join(shlex.quote(str(a)) for a in (task.get("extra_args") or []) if str(a).strip())
        shell_cmd = (
            f"mkdir -p /content/logs && rm -f {shlex.quote(rc_path)} && "
            f"{env_prefix} "
            f"{shlex.quote(af3_info['af3_py'])} {shlex.quote(af3_info['af3_script'])} "
            f"--input_dir={shlex.quote('/content/af3_in/'+tid)} --output_dir={shlex.quote('/content/af3_out/'+tid)} "
            f"--model_dir={shlex.quote(af3_info['model_dir'])} --jax_compilation_cache_dir={shlex.quote(af3_info['jax_cache_dir'])} "
            f"--norun_data_pipeline {extra} > {shlex.quote(log_path)} 2>&1; echo $? > {shlex.quote(rc_path)}"
        )
        colab_exec_py(sname, f"import subprocess; subprocess.Popen(['bash','-lc',{shell_cmd!r}], start_new_session=True, close_fds=True)", timeout=60)
        t0 = time.time()
        while not _STOP_EVENT.is_set() and (time.time() - t0) < 7200:
            time.sleep(20)
            with self._ka_lock:
                self.ka_mgr.ensure(sname, sname, slot_state="RUNNING")
            res = colab_exec_py(sname, f"import pathlib; rc=pathlib.Path({rc_path!r}); print('RC:' + (rc.read_text().strip() if rc.exists() else 'RUNNING'))", timeout=45)
            rc_line = next((l[3:].strip() for l in res.stdout.splitlines() if l.startswith("RC:")), "RUNNING")
            if rc_line != "RUNNING":
                if rc_line != "0":
                    raise RuntimeError(f"AF3 {tid} failed rc={rc_line}")
                break
        else:
            raise RuntimeError(f"AF3 {tid} timed out")
        # Mark compute complete before shipping back so transfer glitches don't re-run GPU work
        task["transfer_pending"] = True
        atomic_write_json(ensure_queue_dirs(self.queue_dir)["running"] / f"{tid}.json", task)
        colab_exec_py(sname, f"import subprocess; subprocess.run(['tar','--zstd','-cf',{('/content/af3_out/'+tid+'.tar.zst')!r},'-C',{('/content/af3_out/'+tid)!r},'.'], check=True)", timeout=120)
        self._download_file_chunked(sname, f"/content/af3_out/{tid}.tar.zst", local_out_tar)
        try:
            ssh_host(whost, f"mkdir -p {shlex.quote(out_work)}", timeout=30)
            scp_to_host(whost, local_out_tar, f"{out_work}/{tid}_out.tar.zst", timeout=300)
            ssh_host(whost, f"tar --zstd -xf {shlex.quote(out_work)}/{shlex.quote(tid)}_out.tar.zst -C {shlex.quote(out_work)} && rm -f {shlex.quote(out_work)}/{shlex.quote(tid)}_out.tar.zst", timeout=120)
        finally:
            local_out_tar.unlink(missing_ok=True)
        finish_task(task, "done", {"elapsed_s": int(time.time() - t0), "slot": sname, "work_output_dir": out_work}, self.queue_dir)

    def slot_loop(self, sname: str) -> None:
        log_msg(f"[{sname}] Global Colab worker loop started.")
        while not _STOP_EVENT.is_set():
            try:
                if not self.ensure_session_live(sname):
                    self.write_status()
                    time.sleep(20)
                    continue
                with self._lock:
                    tier = self.slots[sname].gpu_tier
                with self._ka_lock:
                    self.ka_mgr.ensure(sname, sname, slot_state="IDLE")
                task = claim_next_pending_task(sname, tier, self.queue_dir)
                if not task:
                    with self._lock:
                        if self.slots[sname].state != "IDLE":
                            self.slots[sname].state = "IDLE"
                            self.slots[sname].idle_since = time.time()
                            self.slots[sname].current_job_id = None
                            self.slots[sname].progress = "IDLE (warm kept alive)"
                    self.write_status()
                    time.sleep(20)
                    continue
                self._set_slot(sname, state="RUNNING", current_job_id=task.get("task_id"), current_project=task.get("project"), current_task_type=task.get("task_type"), idle_since=None)
                try:
                    if task.get("task_type") == "af3_batch":
                        self._run_af3_task(sname, task)
                    else:
                        raise ValueError(f"Unsupported task_type for global colab pool: {task.get('task_type')}")
                    with self._lock:
                        self.slots[sname].completed_tasks += 1
                except Exception as exc:
                    err = str(exc)[-600:]
                    finish_task(task, "failed", {"error": err, "slot": sname}, self.queue_dir)
                    with self._lock:
                        self.slots[sname].failed_tasks += 1
                        self.slots[sname].last_error = err
            except Exception as exc:
                self._set_slot(sname, state="ERROR", last_error=str(exc)[-400:])
                self.write_status()
                time.sleep(30)

    def run_daemon(self) -> int:
        signal.signal(signal.SIGTERM, lambda s, f: _STOP_EVENT.set())
        signal.signal(signal.SIGINT, lambda s, f: _STOP_EVENT.set())
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        STAGING_DIR.mkdir(parents=True, exist_ok=True)
        ensure_queue_dirs(self.queue_dir)
        log_msg(f"Global Colab Pool daemon starting (max_slots={self.max_slots}, tiers={self.alloc_gpu_tiers}, auto_stop_on_idle=False)")
        self.reconcile_stale_running()
        self.write_status()
        threads = []
        for i, sname in enumerate(sorted(self.slots)):
            t = threading.Thread(target=self.slot_loop, args=(sname,), name=sname, daemon=True)
            t.start()
            threads.append(t)
            if i + 1 < len(self.slots):
                time.sleep(5)
        while not _STOP_EVENT.is_set():
            self.write_status()
            _STOP_EVENT.wait(15)
        for t in threads:
            t.join(timeout=20)
        with self._ka_lock:
            self.ka_mgr.stop_all()
        self.write_status()
        log_msg("Global Colab Pool daemon exited cleanly (live VMs kept warm).")
        return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    p_dm = sub.add_parser("daemon")
    p_dm.add_argument("--max-slots", type=int, default=2)
    p_dm.add_argument("--alloc-gpu-tiers", default="G4,A100,L4")
    p_dm.add_argument("--queue-dir", type=Path, default=QUEUE_DIR)
    p_dm.add_argument("--keep-vms-on-exit", action="store_true", default=True)
    args = ap.parse_args()
    if args.cmd == "status":
        print(STATUS_JSON.read_text(encoding="utf-8") if STATUS_JSON.is_file() else json.dumps({"queue_counts": {k: len(v) for k, v in list_queue().items()}}, indent=2))
        return 0
    if args.cmd == "daemon":
        tiers = tuple(t.strip().upper() for t in args.alloc_gpu_tiers.split(",") if t.strip())
        return GlobalColabPoolManager(max_slots=args.max_slots, alloc_gpu_tiers=tiers, queue_dir=args.queue_dir).run_daemon()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
