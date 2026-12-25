#!/usr/bin/env python3
"""Colab Runtime Survival Guard (Project-Agnostic, Zero-Secret Module & CLI).

Packages the four proven zero-drop Colab GPU survival primitives:
1. Zero-`rclone` Google Drive REST downloader (Upstream `google-colab-cli` Issue #364):
   mint short-lived OAuth2 `access_token` locally from `rclone.conf` (never upload
   `.rclone*.conf` or install/run `rclone` on Colab) and stream archives via Drive
   REST v3 (`alt=media`) straight into `tar --zstd -xf -`, immediately unlinking the
   short-lived token file.
2. Dedicated 2nd-kernel persistent WebSocket keepalive:
   clone the session entry into `keepalive_<slot>.json` (`0o600`) with
   `"kernel_id": null, "session_id": null` so the primary session file stays clean,
   and run a 20 s heartbeat + 60 s WebSocket ping via `colab exec --timeout 0`
   (rotating every 2700 s before the 3600 s proxy-token expiry) to prevent Google's
   `/tun/m/` proxy from reaping idle/detached VMs at ~133 s.
3. Ubuntu 24.04 Noble `r2u` apt repo strip + strict warmup-before-keepalive ordering:
   avoid the 60-90 s `r2u.stat.illinois.edu` hang during `apt-get update` and launch
   Kernel #1 warmup BEFORE spawning Kernel #2 keepalive.
4. Strict `owned_sessions` isolation, serialized allocation (`<= 1` in-flight),
   `COLAB_CLI_ASSIGN_RETRIES=2`, and `df-vmlinux` read-only monitor window pop-up
   (zero `colab ssh` -> zero `HTTP 429`).
5. Persistent Keep-Warm & One-Time Env Reuse Law (`auto_stop_on_idle=False`):
   never close a live warmed VM after finishing one job; chain the next job onto
   the same warmed VM within 10 s reusing `/content/openmm_cuda_env` with 0 s
   re-setup, and keep the 2nd-kernel WebSocket keepalive running even when `IDLE`
   so warm VMs survive queue gaps until explicitly stopped.
"""
from __future__ import annotations

import argparse
import base64
import configparser
import json
import os
import py_compile
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence, TypeVar

T = TypeVar("T")
U = TypeVar("U")

DEFAULT_TOKEN_PATH = "/tmp/.gd_cache_token.json"
KEEPALIVE_HEARTBEAT_SEC = 20
KEEPALIVE_WS_PING_SEC = 60
KEEPALIVE_ROTATE_SEC = 2700.0
PROXY_TOKEN_TTL_SEC = 3600.0
COLAB_CLI_ASSIGN_RETRIES_DEFAULT = "2"
COLAB_CLI_RETRY_BACKOFF_DEFAULT = "2"
AUTO_STOP_ON_IDLE = False
IDLE_CHAIN_MAX_SEC = 10.0
DEFAULT_ENV_REUSE_DIR = "/content/openmm_cuda_env"

NOBLE_R2U_STRIP_ZSTD_CMD = (
    "rm -f /etc/apt/sources.list.d/*r2u* && "
    "sed -i '/r2u\\.stat\\.illinois\\.edu/d' /etc/apt/sources.list /etc/apt/sources.list.d/*.list 2>/dev/null; "
    "apt-get update -qq && apt-get install -y -qq zstd"
)


def _atomic_write_text(path: Path, text: str, mode: int | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp.{os.getpid()}.{uuid.uuid4().hex[:6]}")
    try:
        tmp.write_text(text, encoding="utf-8")
        if mode is not None:
            os.chmod(tmp, mode)
        os.replace(tmp, path)
        if mode is not None:
            os.chmod(path, mode)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def _atomic_write_json(path: Path, payload: Mapping[str, Any], mode: int | None = None) -> None:
    _atomic_write_text(path, json.dumps(payload, indent=2) + "\n", mode=mode)


def _sanitize_slot_slug(name: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9._-]+", "_", str(name).strip())
    return slug or "slot"


# ---------------------------------------------------------------------------
# 1. Zero-rclone Google Drive REST Downloader (Upstream Issue #364 mitigation)
# ---------------------------------------------------------------------------


def _refresh_oauth_token_http(client_id: str, client_secret: str, refresh_token: str, timeout_s: float = 20.0) -> str:
    body = urllib.parse.urlencode(
        {
            "client_id": client_id,
            "client_secret": client_secret,
            "refresh_token": refresh_token,
            "grant_type": "refresh_token",
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        "https://oauth2.googleapis.com/token",
        data=body,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    tok = str(data.get("access_token") or "")
    if not tok:
        raise RuntimeError("OAuth2 refresh endpoint returned empty access_token")
    return tok


def mint_drive_access_token(
    rclone_conf: str | Path,
    remote: str = "gdrive",
    *,
    rclone_bin: str | Path | None = None,
    refresh_via_rclone: bool = True,
    timeout_s: float = 20.0,
) -> str:
    """Refresh locally and return a short-lived Drive OAuth2 access token.

    NEVER uploads `rclone.conf` or `refresh_token` to Colab, and NEVER runs
    `rclone` on Colab (Upstream `google-colab-cli` Issue #364 triggers GPU
    revocation when `rclone` runs on the remote runtime).
    """
    conf_path = Path(rclone_conf).expanduser()
    if not conf_path.exists():
        raise FileNotFoundError(f"Drive config not found: {conf_path}")

    remote_sec = str(remote).split(":", 1)[0].strip() or "gdrive"
    resolved_bin = (
        Path(rclone_bin).expanduser()
        if rclone_bin is not None
        else Path(shutil.which("rclone") or (Path.home() / ".local" / "bin" / "rclone"))
    )

    if refresh_via_rclone and resolved_bin.exists():
        try:
            subprocess.run(
                [str(resolved_bin), "about", f"{remote_sec}:", "--config", str(conf_path)],
                capture_output=True,
                text=True,
                timeout=timeout_s,
                check=False,
            )
        except Exception:
            pass

    cp = configparser.ConfigParser()
    cp.read(conf_path, encoding="utf-8")
    if remote_sec not in cp:
        raise KeyError(f"Remote section {remote_sec!r} not found in {conf_path}")

    sec = cp[remote_sec]
    tok_raw = sec.get("token", "")
    tok_data = json.loads(tok_raw) if tok_raw else {}
    access_tok = str(tok_data.get("access_token") or "").strip()

    if not access_tok:
        client_id = str(sec.get("client_id") or "").strip()
        client_secret = str(sec.get("client_secret") or "").strip()
        refresh_token = str(tok_data.get("refresh_token") or "").strip()
        if client_id and client_secret and refresh_token:
            access_tok = _refresh_oauth_token_http(client_id, client_secret, refresh_token, timeout_s=timeout_s)

    if not access_tok:
        raise RuntimeError(f"Unable to mint access_token for remote {remote_sec!r}")
    return access_tok


def build_remote_token_stage_snippet(
    access_token: str,
    token_path: str = DEFAULT_TOKEN_PATH,
) -> str:
    """Build remote Python lines to stage only the short-lived `access_token` (`0o600`)."""
    tok_b64 = base64.b64encode(json.dumps({"access_token": str(access_token)}).encode("utf-8")).decode("ascii")
    lines = [
        "import base64, os, pathlib",
        f"tp = pathlib.Path({str(token_path)!r})",
        f"tp.write_bytes(base64.b64decode({tok_b64!r}))",
        "os.chmod(tp, 0o600)",
    ]
    return "\n".join(lines) + "\n"


def build_drive_rest_extract_snippet(
    folder: str,
    filename: str,
    dest_dir: str = "/",
    token_path: str = DEFAULT_TOKEN_PATH,
) -> str:
    """Build a zero-`rclone` remote Python snippet that streams a `.tar.zst` via Drive REST v3.

    Streams `GET https://www.googleapis.com/drive/v3/files/<id>?alt=media` directly
    into `tar --zstd -xf - -C <dest_dir>` and immediately unlinks `token_path` in a
    `finally:` block.
    """
    folder_name = str(folder).split(":", 1)[-1].strip("/")
    if not folder_name:
        raise ValueError("folder must be non-empty")
    file_name = str(filename).strip()
    if not file_name:
        raise ValueError("filename must be non-empty")
    strip_cmd = build_noble_r2u_strip_cmd()
    return (
        "import json, pathlib, shutil, subprocess\n"
        "import requests\n\n"
        f"_tok_path = pathlib.Path({str(token_path)!r})\n"
        f"_folder_name = {folder_name!r}\n"
        f"_file_name = {file_name!r}\n"
        f"_dest_dir = {str(dest_dir)!r}\n"
        "try:\n"
        "    if not shutil.which('zstd'):\n"
        f"        subprocess.run(['bash', '-lc', {strip_cmd!r}], check=False)\n"
        "    _tok_data = json.loads(_tok_path.read_text(encoding='utf-8'))\n"
        "    _headers = {'Authorization': 'Bearer ' + str(_tok_data['access_token'])}\n"
        "    _fld_resp = requests.get(\n"
        "        'https://www.googleapis.com/drive/v3/files',\n"
        "        headers=_headers,\n"
        "        params={\n"
        "            'q': f\"name='{_folder_name}' and mimeType='application/vnd.google-apps.folder' and trashed=false\",\n"
        "            'fields': 'files(id,name)',\n"
        "        },\n"
        "        timeout=30,\n"
        "    )\n"
        "    _fld_resp.raise_for_status()\n"
        "    _folders = _fld_resp.json().get('files') or []\n"
        "    if not _folders:\n"
        "        raise FileNotFoundError(f'Drive folder not found: {_folder_name}')\n"
        "    _fld_id = _folders[0]['id']\n"
        "    _f_resp = requests.get(\n"
        "        'https://www.googleapis.com/drive/v3/files',\n"
        "        headers=_headers,\n"
        "        params={\n"
        "            'q': f\"'{_fld_id}' in parents and name='{_file_name}' and trashed=false\",\n"
        "            'fields': 'files(id,name,size)',\n"
        "        },\n"
        "        timeout=30,\n"
        "    )\n"
        "    _f_resp.raise_for_status()\n"
        "    _files = _f_resp.json().get('files') or []\n"
        "    if not _files:\n"
        "        raise FileNotFoundError(f'Drive file not found: {_folder_name}/{_file_name}')\n"
        "    _finfo = _files[0]\n"
        "    _dl = requests.get(\n"
        "        f\"https://www.googleapis.com/drive/v3/files/{_finfo['id']}?alt=media\",\n"
        "        headers=_headers,\n"
        "        stream=True,\n"
        "        timeout=120,\n"
        "    )\n"
        "    _dl.raise_for_status()\n"
        "    _tar_proc = subprocess.Popen(['tar', '--zstd', '-xf', '-', '-C', _dest_dir], stdin=subprocess.PIPE)\n"
        "    try:\n"
        "        for _chunk in _dl.iter_content(chunk_size=4 * 1024 * 1024):\n"
        "            if _chunk:\n"
        "                _tar_proc.stdin.write(_chunk)\n"
        "    finally:\n"
        "        if _tar_proc.stdin is not None:\n"
        "            _tar_proc.stdin.close()\n"
        "    _rc_tar = _tar_proc.wait()\n"
        "    if _rc_tar != 0:\n"
        "        raise RuntimeError(f'tar --zstd extract failed rc={_rc_tar}')\n"
        "finally:\n"
        "    _tok_path.unlink(missing_ok=True)\n"
    )


# ---------------------------------------------------------------------------
# 2. Dedicated 2nd-Kernel Persistent WebSocket Keepalive
# ---------------------------------------------------------------------------


def prepare_keepalive_config(
    colab_config: str | Path,
    session_name: str,
    state_dir: str | Path,
    *,
    slot_name: str | None = None,
) -> Path:
    """Create `keepalive_<slot>.json` (`0o600`) with `kernel_id=None, session_id=None`.

    Supports both `{"sessions": {name: ...}}` and flat `{name: ...}` `sessions.json`
    schemas while leaving the primary `colab_config` file completely untouched.
    """
    cfg_path = Path(colab_config).expanduser()
    raw = json.loads(cfg_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"Expected JSON object in {cfg_path}")

    if isinstance(raw.get("sessions"), dict):
        sess_map = raw["sessions"]
        if session_name not in sess_map or not isinstance(sess_map[session_name], dict):
            raise KeyError(f"Session {session_name!r} not found in {cfg_path}")
        entry = dict(sess_map[session_name])
        entry["kernel_id"] = None
        entry["session_id"] = None
        ka_payload: dict[str, Any] = {**raw, "sessions": {session_name: entry}}
    elif session_name in raw and isinstance(raw[session_name], dict):
        entry = dict(raw[session_name])
        entry["kernel_id"] = None
        entry["session_id"] = None
        ka_payload = {session_name: entry}
    else:
        raise KeyError(f"Session {session_name!r} not found in {cfg_path}")

    slug = _sanitize_slot_slug(slot_name or session_name)
    ka_cfg = Path(state_dir).expanduser() / f"keepalive_{slug}.json"
    _atomic_write_json(ka_cfg, ka_payload, mode=0o600)
    return ka_cfg


def ensure_keepalive_script(
    state_dir: str | Path,
    *,
    heartbeat_sec: int = KEEPALIVE_HEARTBEAT_SEC,
) -> Path:
    """Write the 20 s heartbeat keepalive loop script into `state_dir`."""
    hb = max(5, int(heartbeat_sec))
    ka_script = Path(state_dir).expanduser() / "keepalive_loop.py"
    code = (
        "import time\n\n"
        "while True:\n"
        '    print("KA", int(time.time()), flush=True)\n'
        f"    time.sleep({hb})\n"
    )
    _atomic_write_text(ka_script, code)
    return ka_script


def build_keepalive_exec_cmd(
    colab_bin: str | Path,
    ka_cfg: str | Path,
    session_name: str,
    ka_script: str | Path,
) -> list[str]:
    return [
        str(colab_bin),
        "--auth=oauth2",
        "--config",
        str(ka_cfg),
        "exec",
        "-s",
        str(session_name),
        "--timeout",
        "0",
        "-f",
        str(ka_script),
    ]


def spawn_second_kernel_keepalive(
    colab_bin: str | Path,
    colab_config: str | Path,
    session_name: str,
    state_dir: str | Path,
    *,
    slot_name: str | None = None,
    heartbeat_sec: int = KEEPALIVE_HEARTBEAT_SEC,
    popen_fn: Callable[..., Any] | None = None,
) -> tuple[Any, float, Path]:
    """Spawn a dedicated 2nd-kernel WebSocket keepalive (`colab exec --timeout 0`).

    Keeps `connections >= 1` and `execution_state: busy` (20 s heartbeat + 60 s
    WebSocket ping) so Google's `/tun/m/` proxy never reaps detached workers at ~133 s,
    while leaving the primary `colab_config` `kernel_id` free.
    """
    ka_cfg = prepare_keepalive_config(
        colab_config=colab_config,
        session_name=session_name,
        state_dir=state_dir,
        slot_name=slot_name,
    )
    ka_script = ensure_keepalive_script(state_dir, heartbeat_sec=heartbeat_sec)
    cmd = build_keepalive_exec_cmd(colab_bin, ka_cfg, session_name, ka_script)
    launcher = popen_fn or subprocess.Popen
    proc = launcher(
        cmd,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    return proc, time.time(), ka_cfg


class KeepaliveManager:
    """Lifecycle manager that maintains and rotates 2nd-kernel keepalives every 2700 s.

    Keeps the 2nd-kernel WebSocket keepalive running across all non-EMPTY states
    (including `IDLE` queue gaps) until explicitly stopped via `stop()` / `stop_all()`.
    """

    def __init__(
        self,
        colab_bin: str | Path,
        colab_config: str | Path,
        state_dir: str | Path,
        *,
        rotate_sec: float = KEEPALIVE_ROTATE_SEC,
        popen_fn: Callable[..., Any] | None = None,
    ) -> None:
        self.colab_bin = Path(colab_bin)
        self.colab_config = Path(colab_config)
        self.state_dir = Path(state_dir)
        self.rotate_sec = float(rotate_sec)
        self.popen_fn = popen_fn or subprocess.Popen
        self._procs: dict[str, tuple[Any, float, Path]] = {}

    def stop(self, slot_name: str) -> None:
        item = self._procs.pop(slot_name, None)
        if item is None:
            return
        proc, _, _ = item
        try:
            if proc.poll() is None:
                try:
                    os.killpg(proc.pid, signal.SIGTERM)
                except (ProcessLookupError, PermissionError, OSError):
                    proc.terminate()
                try:
                    proc.wait(timeout=3.0)
                except Exception:
                    try:
                        os.killpg(proc.pid, signal.SIGKILL)
                    except (ProcessLookupError, PermissionError, OSError):
                        proc.kill()
        except Exception:
            pass

    def stop_all(self) -> None:
        for slot_name in list(self._procs):
            self.stop(slot_name)

    def ensure(
        self,
        slot_name: str,
        session_name: str,
        *,
        slot_state: str = "IDLE",
        now_ts: float | None = None,
    ) -> tuple[Any, float, Path] | None:
        if not should_keepalive_run(slot_state):
            self.stop(slot_name)
            return None
        ts = time.time() if now_ts is None else float(now_ts)
        existing = self._procs.get(slot_name)
        if existing is not None:
            proc, started_ts, ka_cfg = existing
            if proc.poll() is None and (ts - started_ts) < self.rotate_sec:
                return existing
            self.stop(slot_name)
        proc, started_ts, ka_cfg = spawn_second_kernel_keepalive(
            self.colab_bin,
            self.colab_config,
            session_name,
            self.state_dir,
            slot_name=slot_name,
            popen_fn=self.popen_fn,
        )
        entry = (proc, ts, ka_cfg)
        self._procs[slot_name] = entry
        return entry


# ---------------------------------------------------------------------------
# 3. Ubuntu 24.04 Noble r2u Strip + Warmup-Before-Keepalive Ordering
# ---------------------------------------------------------------------------


def build_noble_r2u_strip_cmd(extra_packages: Sequence[str] = ()) -> str:
    """Return the exact Ubuntu 24.04 Noble `r2u` apt strip + `zstd` install command."""
    cmd = NOBLE_R2U_STRIP_ZSTD_CMD
    extras = [shlex.quote(str(p)) for p in extra_packages if str(p).strip()]
    if extras:
        cmd = f"{cmd} {' '.join(extras)}"
    return cmd


def launch_warmup_then_keepalive(
    warmup_fn: Callable[[], T],
    keepalive_fn: Callable[[], U],
) -> tuple[T, U]:
    """Enforce strict ordering: launch Kernel #1 warmup FIRST, THEN spawn Kernel #2 keepalive."""
    warmup_res = warmup_fn()
    keepalive_res = keepalive_fn()
    return warmup_res, keepalive_res


# ---------------------------------------------------------------------------
# 4. Strict Ownership, Serialized Alloc, Retries, & Read-Only Window Monitor
# ---------------------------------------------------------------------------


def is_owned_session(
    session_name: str,
    owned_sessions: set[str],
    *,
    prefix: str = "",
    colab_config: Path | None = None,
) -> bool:
    """Strictly isolate pool-owned sessions from foreign sessions on the same account."""
    sname = str(session_name)
    if prefix and not sname.startswith(prefix):
        return False
    if sname in owned_sessions:
        return True
    if colab_config is not None and colab_config.exists():
        try:
            cfg = json.loads(colab_config.read_text(encoding="utf-8"))
            sess_map = (
                cfg.get("sessions")
                if isinstance(cfg, dict) and isinstance(cfg.get("sessions"), dict)
                else cfg
            )
            if isinstance(sess_map, dict) and sname in sess_map:
                owned_sessions.add(sname)
                return True
        except Exception:
            pass
    return False


def can_launch_serialized_alloc(in_flight_count: int, *, max_in_flight: int = 1) -> bool:
    """Enforce serialized allocation (`<= 1` concurrent alloc in flight)."""
    return int(in_flight_count) < int(max_in_flight)


def build_alloc_env(
    base_env: Mapping[str, str] | None = None,
    *,
    retries: int = int(COLAB_CLI_ASSIGN_RETRIES_DEFAULT),
    retry_backoff: int = int(COLAB_CLI_RETRY_BACKOFF_DEFAULT),
) -> dict[str, str]:
    """Return environment dict with `COLAB_CLI_ASSIGN_RETRIES=2` and fast retry backoff."""
    env = dict(os.environ if base_env is None else base_env)
    env["COLAB_CLI_ASSIGN_RETRIES"] = str(int(retries))
    env["COLAB_CLI_RETRY_BACKOFF"] = str(int(retry_backoff))
    return env


def build_readonly_monitor_cmd(
    status_json: str | Path,
    slot_name: str,
    log_path: str | Path,
    *,
    tail_lines: int = 12,
    poll_sec: int = 5,
) -> str:
    """Build a read-only `prd-ai` tail/status monitor command (ZERO `colab ssh`)."""
    remote_py = (
        "import json; "
        f"d=json.load(open({str(status_json)!r})); "
        f"s=[x for x in d.get('active_slots',[]) if x.get('slot_name')=={str(slot_name)!r}]; "
        "print(json.dumps(s[0] if s else {}, indent=2))"
    )
    return (
        "bash -lc "
        + shlex.quote(
            f"while true; do clear; date -u; python3 -c {shlex.quote(remote_py)}; "
            f"echo ---LOG---; tail -n {int(tail_lines)} {shlex.quote(str(log_path))} 2>/dev/null; "
            f"sleep {max(1, int(poll_sec))}; done"
        )
    )


def pop_df_vmlinux_monitor_window(
    session_name: str,
    tier: str,
    remote_cmd: str,
    *,
    host: str = "df-vmlinux",
    ssh_jump_target: str = "prd-ai",
    popen_fn: Callable[..., Any] | None = None,
) -> Any:
    """Open a read-only `gnome-terminal` window on `df-vmlinux` without `colab ssh`."""
    if "colab ssh" in remote_cmd:
        raise ValueError("Monitor command MUST NOT invoke `colab ssh` (triggers HTTP 429)")
    title = f"Colab GPU: {session_name} ({tier})"
    df_cmd = (
        "env DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus "
        "WAYLAND_DISPLAY=wayland-0 DISPLAY=:0 "
        f"/usr/bin/gnome-terminal --title={shlex.quote(title)} "
        f"-- ssh -t {shlex.quote(ssh_jump_target)} {shlex.quote(remote_cmd)}"
    )
    launcher = popen_fn or subprocess.Popen
    return launcher(
        ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=5", host, df_cmd],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )


# ---------------------------------------------------------------------------
# 5. Persistent Keep-Warm & One-Time Env Reuse Law (auto_stop_on_idle=False)
# ---------------------------------------------------------------------------


def assert_persistent_keep_warm(auto_stop_on_idle: bool = AUTO_STOP_ON_IDLE) -> None:
    """Enforce `auto_stop_on_idle=False` so live warmed VMs are never auto-closed."""
    if auto_stop_on_idle:
        raise ValueError(
            "auto_stop_on_idle=True violates Persistent Keep-Warm Law (`PI Time > CUs`: "
            "never close a live warmed VM after finishing a job; chain next job within <= 10s)."
        )


def should_keepalive_run(slot_state: str) -> bool:
    """Return True for all live slot states, INCLUDING `IDLE` across queue gaps."""
    return str(slot_state).strip().upper() != "EMPTY"


def should_reuse_warm_env(env_python_exists: bool, marker_exists: bool = True) -> bool:
    """Return True when `/content/openmm_cuda_env/bin/python` is ready for 0s re-setup."""
    return bool(env_python_exists and marker_exists)


def build_env_reuse_check_snippet(env_dir: str = DEFAULT_ENV_REUSE_DIR) -> str:
    """Build remote check verifying `/content/openmm_cuda_env/bin/python` exists (0s re-setup)."""
    py_path = f"{str(env_dir).rstrip('/')}/bin/python"
    return (
        "import pathlib\n"
        f"_p = pathlib.Path({py_path!r})\n"
        "print('WARM_ENV_REUSE_OK' if _p.exists() else 'WARM_ENV_MISSING')\n"
    )


# ---------------------------------------------------------------------------
# Built-in Self-Test & CLI
# ---------------------------------------------------------------------------


def run_self_test() -> dict[str, Any]:
    """Run built-in unit assertions verifying all 4 survival primitives."""
    py_compile.compile(str(Path(__file__).resolve()), doraise=True)

    with tempfile.TemporaryDirectory(prefix="colab_guard_selftest_") as td:
        tmp = Path(td)

        # 1. Zero-rclone Drive REST snippet + local token minting (mocked rclone.conf)
        fake_rclone = tmp / "rclone.conf"
        fake_rclone.write_text(
            "[gdrive]\n"
            "type = drive\n"
            'token = {"access_token": "ya29.test_short_lived", "token_type": "Bearer"}\n',
            encoding="utf-8",
        )
        os.chmod(fake_rclone, 0o600)
        minted = mint_drive_access_token(fake_rclone, "gdrive", refresh_via_rclone=False)
        assert minted == "ya29.test_short_lived", f"Unexpected minted token: {minted!r}"

        stage_snip = build_remote_token_stage_snippet(minted, DEFAULT_TOKEN_PATH)
        assert "0o600" in stage_snip
        assert "rclone" not in stage_snip.lower()

        rest_snip = build_drive_rest_extract_snippet("gdrive:af3_colab_cache", "openmm_cuda_env.tar.zst")
        assert "rclone" not in rest_snip.lower(), "Generated remote snippet MUST NOT contain rclone"
        assert "https://www.googleapis.com/drive/v3/files" in rest_snip
        assert "?alt=media" in rest_snip
        assert "tar" in rest_snip and "--zstd" in rest_snip
        assert "unlink(missing_ok=True)" in rest_snip
        compile(rest_snip, "<rest_snippet>", "exec")

        # 2. Dedicated 2nd-kernel keepalive config (`kernel_id=None`, `0o600`, primary untouched)
        for schema_name, cfg_obj in [
            (
                "wrapped",
                {
                    "sessions": {
                        "slot-1": {"name": "slot-1", "kernel_id": "k-prim", "session_id": "s-prim", "endpoint": "e1"},
                        "slot-2": {"name": "slot-2", "kernel_id": "k-2", "session_id": "s-2", "endpoint": "e2"},
                    }
                },
            ),
            (
                "flat",
                {
                    "slot-1": {"name": "slot-1", "kernel_id": "k-prim", "session_id": "s-prim", "endpoint": "e1"},
                },
            ),
        ]:
            cfg_file = tmp / f"sessions_{schema_name}.json"
            cfg_file.write_text(json.dumps(cfg_obj), encoding="utf-8")
            before_text = cfg_file.read_text(encoding="utf-8")

            captured_cmds: list[list[str]] = []

            class _FakeProc:
                pid = 4242

                def poll(self) -> None:
                    return None

            def _fake_popen(cmd: list[str], **kwargs: Any) -> _FakeProc:
                captured_cmds.append(list(cmd))
                assert kwargs.get("start_new_session") is True
                return _FakeProc()

            state_dir = tmp / f"state_{schema_name}"
            proc, started_ts, ka_cfg = spawn_second_kernel_keepalive(
                "colab", cfg_file, "slot-1", state_dir, popen_fn=_fake_popen
            )
            assert proc.pid == 4242 and started_ts > 0
            assert cfg_file.read_text(encoding="utf-8") == before_text, "Primary config must stay untouched"
            assert (os.stat(ka_cfg).st_mode & 0o777) == 0o600, "keepalive config must be 0o600"
            ka_json = json.loads(ka_cfg.read_text(encoding="utf-8"))
            entry = ka_json["sessions"]["slot-1"] if "sessions" in ka_json else ka_json["slot-1"]
            assert entry["kernel_id"] is None and entry["session_id"] is None
            assert captured_cmds and "--timeout" in captured_cmds[0] and "0" in captured_cmds[0]

        # 3. Noble r2u strip syntax + warmup-before-keepalive strict ordering
        strip_cmd = build_noble_r2u_strip_cmd()
        assert strip_cmd == (
            "rm -f /etc/apt/sources.list.d/*r2u* && "
            "sed -i '/r2u\\.stat\\.illinois\\.edu/d' /etc/apt/sources.list /etc/apt/sources.list.d/*.list 2>/dev/null; "
            "apt-get update -qq && apt-get install -y -qq zstd"
        )
        order: list[str] = []
        w_res, k_res = launch_warmup_then_keepalive(
            lambda: (order.append("warmup_k1"), "warm_ok")[1],
            lambda: (order.append("keepalive_k2"), "ka_ok")[1],
        )
        assert order == ["warmup_k1", "keepalive_k2"]
        assert (w_res, k_res) == ("warm_ok", "ka_ok")

        # 4. Ownership isolation, serialized alloc <= 1, retries=2, df-vmlinux window (zero colab ssh)
        owned: set[str] = set()
        assert is_owned_session("slot-1", owned, prefix="slot-", colab_config=tmp / "sessions_flat.json") is True
        assert is_owned_session("foreign-9", owned, prefix="slot-", colab_config=tmp / "sessions_flat.json") is False
        assert can_launch_serialized_alloc(0) is True
        assert can_launch_serialized_alloc(1) is False
        env = build_alloc_env({})
        assert env["COLAB_CLI_ASSIGN_RETRIES"] == "2"

        mon_cmd = build_readonly_monitor_cmd("/tmp/status.json", "slot-1", "/tmp/slot-1.log")
        assert "colab ssh" not in mon_cmd
        win_cmds: list[list[str]] = []
        pop_df_vmlinux_monitor_window(
            "slot-1",
            "L4",
            mon_cmd,
            popen_fn=lambda cmd, **kw: win_cmds.append(list(cmd)) or _FakeProc(),
        )
        assert win_cmds and win_cmds[0][0] == "ssh" and "df-vmlinux" in win_cmds[0]
        assert "colab ssh" not in " ".join(win_cmds[0])

        # 5. Persistent Keep-Warm & One-Time Env Reuse Law (`auto_stop_on_idle=False`)
        assert AUTO_STOP_ON_IDLE is False
        assert IDLE_CHAIN_MAX_SEC <= 10.0
        assert_persistent_keep_warm(False)
        try:
            assert_persistent_keep_warm(True)
            raise AssertionError("Expected ValueError for auto_stop_on_idle=True")
        except ValueError:
            pass
        assert should_keepalive_run("IDLE") is True
        assert should_keepalive_run("RUNNING") is True
        assert should_keepalive_run("EMPTY") is False
        assert should_reuse_warm_env(True, True) is True
        reuse_snip = build_env_reuse_check_snippet(DEFAULT_ENV_REUSE_DIR)
        assert "/content/openmm_cuda_env/bin/python" in reuse_snip
        assert "rclone" not in reuse_snip.lower()
        ka_mgr = KeepaliveManager("colab", tmp / "sessions_flat.json", tmp / "ka_mgr", popen_fn=_fake_popen)
        ka_entry = ka_mgr.ensure("slot-1", "slot-1", slot_state="IDLE", now_ts=100.0)
        assert ka_entry is not None
        ka_same = ka_mgr.ensure("slot-1", "slot-1", slot_state="IDLE", now_ts=200.0)
        assert ka_same is ka_entry

    return {
        "status": "PASS",
        "checks": [
            "py_compile",
            "zero_rclone_drive_rest_snippet",
            "keepalive_kernel_id_none_and_0o600",
            "noble_r2u_strip_syntax",
            "warmup_before_keepalive_order",
            "owned_sessions_and_serialized_alloc",
            "df_vmlinux_readonly_window_zero_colab_ssh",
            "persistent_keep_warm_and_env_reuse_law",
        ],
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Colab Runtime Survival Guard")
    parser.add_argument("--self-test", action="store_true", help="Run built-in survival primitive unit checks")
    parser.add_argument("--noble-r2u-cmd", action="store_true", help="Print the Ubuntu 24.04 Noble r2u strip command")
    parser.add_argument("--drive-snippet", nargs=2, metavar=("FOLDER", "FILENAME"), help="Print zero-rclone Drive REST extract snippet")
    parser.add_argument("--dest-dir", default="/", help="Extraction destination directory for --drive-snippet")
    parser.add_argument("--token-path", default=DEFAULT_TOKEN_PATH, help="Remote token JSON path for --drive-snippet")
    args = parser.parse_args(argv)

    if args.self_test:
        res = run_self_test()
        print(json.dumps(res, indent=2))
        return 0
    if args.noble_r2u_cmd:
        print(build_noble_r2u_strip_cmd())
        return 0
    if args.drive_snippet:
        print(
            build_drive_rest_extract_snippet(
                args.drive_snippet[0],
                args.drive_snippet[1],
                dest_dir=args.dest_dir,
                token_path=args.token_path,
            )
        )
        return 0

    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
