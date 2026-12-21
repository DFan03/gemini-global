#!/usr/bin/env python3
"""Idempotent burst GPU node bootstrapper, LAN wave-transfer, and pre-flight verifier."""
from __future__ import annotations

import argparse
import ipaddress
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from fleet_watchdog import atomic_write_json, load_json_safe  # noqa: E402

VALID_STACKS = ("md", "af3", "rfd4", "mpnn")

STACK_WAVE_SPECS: list[dict[str, Any]] = [
    {
        "wave": "Wave-1",
        "label": "MD",
        "stacks": ["md"],
        "items": [
            {"dst": "/data/miniforge3/envs/mtgase_md", "seed_candidates": ["/data/miniforge3/envs/mtgase_md", "/data/dongli/miniforge3/envs/mtgase_md"]},
        ],
    },
    {
        "wave": "Wave-2A",
        "label": "AF3",
        "stacks": ["af3"],
        "items": [
            {"dst": "/data/miniforge3/envs/af3", "seed_candidates": ["/data/miniforge3/envs/af3", "/data/dongli/miniforge3/envs/af3"]},
            {"dst": "/data/tools/alphafold3", "seed_candidates": ["/data/tools/alphafold3", "/data/dongli/tools/alphafold3"]},
            {"dst": "/data/weights/af3", "seed_candidates": ["/data/weights/af3", "/data/dongli/weights/af3"]},
        ],
    },
    {
        "wave": "Wave-2B",
        "label": "RFD4+MPNN+HF",
        "stacks": ["rfd4", "mpnn"],
        "items_by_stack": {
            "rfd4": [
                {"dst": "/data/miniforge3/envs/rfd4", "seed_candidates": ["/data/miniforge3/envs/rfd4", "/data/dongli/miniforge3/envs/rfd4"]},
                {"dst": "/data/tools/rfd4_proteina", "seed_candidates": ["/data/tools/rfd4_proteina", "/data/dongli/tools/rfd4_proteina"]},
            ],
            "mpnn": [
                {"dst": "/data/miniforge3/envs/mpnn", "seed_candidates": ["/data/miniforge3/envs/mpnn", "/data/dongli/miniforge3/envs/mpnn"]},
                {"dst": "/data/tools/LigandMPNN", "seed_candidates": ["/data/tools/LigandMPNN", "/data/dongli/tools/LigandMPNN"]},
                {"dst": "/data/tools/ProteinMPNN", "seed_candidates": ["/data/tools/ProteinMPNN", "/data/dongli/tools/ProteinMPNN"]},
                {"dst": "/data/weights/mpnn", "seed_candidates": ["/data/weights/mpnn", "/data/dongli/weights/mpnn"]},
            ],
        },
        "hf_item": {"dst": "/data/cache/hf", "seed_candidates": ["/data/cache/hf", "/data/dongli/hf_cache"]},
    },
]

SYMLINK_CHECK_ROOTS = (
    "/data/cache/hf",
    "/data/dongli/hf_cache",
    "/data/tools",
    "/data/weights",
    "/data/miniforge3/envs",
)

IGNORED_FS_TYPES = {
    "tmpfs",
    "devtmpfs",
    "overlay",
    "squashfs",
    "proc",
    "sysfs",
    "cgroup",
    "cgroup2",
    "efivarfs",
    "devpts",
    "securityfs",
    "pstore",
    "debugfs",
    "tracefs",
    "fusectl",
    "configfs",
}


def _utc_now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def parse_stacks(stacks_csv: str) -> list[str]:
    """Validate and normalize comma-separated stack names in canonical order."""
    raw = [s.strip().lower() for s in stacks_csv.split(",") if s.strip()]
    if not raw:
        raise ValueError("At least one stack must be specified.")
    unknown = [s for s in raw if s not in VALID_STACKS]
    if unknown:
        raise ValueError(f"Unsupported stacks: {unknown}. Valid: {list(VALID_STACKS)}")
    return [s for s in VALID_STACKS if s in set(raw)]


def render_ssh_host_block(
    alias: str,
    hostname: str,
    user: str,
    port: int = 22,
    identity_file: str | None = None,
) -> str:
    """Render an idempotent SSH config Host block."""
    lines = [
        f"Host {alias}",
        f"    HostName {hostname}",
        f"    User {user}",
        f"    Port {int(port)}",
    ]
    if identity_file:
        lines.append(f"    IdentityFile {identity_file}")
    lines.extend([
        "    IdentitiesOnly yes",
        "    ConnectTimeout 15",
        "    ServerAliveInterval 30",
    ])
    return "\n".join(lines) + "\n"


def upsert_ssh_config(
    config_text: str,
    alias: str,
    hostname: str,
    user: str,
    port: int = 22,
    identity_file: str | None = None,
) -> str:
    """Insert or replace an exact `Host <alias>` block idempotently in SSH config text."""
    block = render_ssh_host_block(alias, hostname, user, port=port, identity_file=identity_file)
    lines = config_text.splitlines(keepends=True)
    host_re = re.compile(r"^\s*(Host|Match)\s+(.+)$", re.IGNORECASE)

    out_chunks: list[str] = []
    idx = 0
    replaced = False
    while idx < len(lines):
        m = host_re.match(lines[idx])
        if m and m.group(1).lower() == "host" and m.group(2).split() == [alias]:
            # Skip existing exact Host <alias> block until next Host/Match or EOF.
            idx += 1
            while idx < len(lines) and not host_re.match(lines[idx]):
                idx += 1
            if not replaced:
                if out_chunks and not out_chunks[-1].endswith("\n\n"):
                    if not out_chunks[-1].endswith("\n"):
                        out_chunks.append("\n")
                    if out_chunks[-1].strip():
                        out_chunks.append("\n")
                out_chunks.append(block)
                replaced = True
            continue
        out_chunks.append(lines[idx])
        idx += 1

    if not replaced:
        prefix = "".join(out_chunks)
        if prefix and not prefix.endswith("\n"):
            prefix += "\n"
        if prefix.strip() and not prefix.endswith("\n\n"):
            prefix += "\n"
        return prefix + block

    result = "".join(out_chunks)
    if not result.endswith("\n"):
        result += "\n"
    return result


def dedupe_authorized_keys(existing_text: str, new_keys: list[str]) -> str:
    """Append missing non-empty public keys without duplicating existing entries."""
    lines = [ln.rstrip("\n") for ln in existing_text.splitlines()]
    present = {ln.strip() for ln in lines if ln.strip() and not ln.strip().startswith("#")}
    for key in new_keys:
        clean = key.strip()
        if clean and not clean.startswith("#") and clean not in present:
            lines.append(clean)
            present.add(clean)
    return ("\n".join(lines) + "\n") if lines else ""


def select_largest_mount(df_output: str) -> dict[str, Any]:
    """Select the largest non-pseudo filesystem mount from `df -PB1 -T` output."""
    candidates: list[dict[str, Any]] = []
    for raw in df_output.splitlines():
        line = raw.strip()
        if not line or line.startswith("Filesystem"):
            continue
        parts = line.split()
        if len(parts) < 7:
            continue
        fs_type = parts[1].lower()
        if fs_type in IGNORED_FS_TYPES:
            continue
        try:
            total_bytes = int(parts[2])
            avail_bytes = int(parts[4])
        except ValueError:
            continue
        mount = " ".join(parts[6:])
        candidates.append({
            "filesystem": parts[0],
            "fs_type": fs_type,
            "total_bytes": total_bytes,
            "avail_bytes": avail_bytes,
            "mount": mount,
        })
    if not candidates:
        return {"filesystem": "/", "fs_type": "unknown", "total_bytes": 0, "avail_bytes": 0, "mount": "/"}
    # Prefer largest total_bytes; break ties toward non-root /data or /mnt mounts.
    candidates.sort(key=lambda c: (c["total_bytes"], c["mount"] != "/", c["avail_bytes"]), reverse=True)
    return candidates[0]


RFC1918_NETWORKS = (
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
)


def select_preferred_lan_ips(ip_output: str) -> list[str]:
    """Extract private RFC1918 IPv4 addresses sorted with `10.x` first."""
    scored: list[tuple[int, str]] = []
    for line in ip_output.splitlines():
        m = re.search(r"\binet\s+(\d+\.\d+\.\d+\.\d+)/\d+", line)
        if not m:
            continue
        ip_str = m.group(1)
        try:
            addr = ipaddress.ip_address(ip_str)
        except ValueError:
            continue
        if not isinstance(addr, ipaddress.IPv4Address):
            continue
        prio = next((idx for idx, net in enumerate(RFC1918_NETWORKS) if addr in net), None)
        if prio is None:
            continue
        scored.append((prio, ip_str))
    scored.sort(key=lambda item: (item[0], item[1]))
    seen: set[str] = set()
    ordered: list[str] = []
    for _, ip_str in scored:
        if ip_str not in seen:
            seen.add(ip_str)
            ordered.append(ip_str)
    return ordered


def build_storage_setup_command(largest_mount: str | None = None) -> str:
    """Build idempotent shell command to bind `/data` onto largest disk & create compatibility symlinks."""
    lines = ["set -euo pipefail"]
    if largest_mount and largest_mount != "/":
        q_target = shlex.quote(f"{largest_mount.rstrip('/')}/data")
        lines.extend([
            f"mkdir -p {q_target}",
            "if [ ! -e /data ]; then",
            f"  ln -sfn {q_target} /data",
            "elif [ -L /data ]; then",
            f"  ln -sfn {q_target} /data",
            "fi",
        ])
    lines.extend([
        "mkdir -p /data/miniforge3/envs /data/tools /data/weights /data/cache/hf /data/dongli /data/tmp",
        "ln -sfn /data/cache/hf /data/dongli/hf_cache",
    ])
    return "\n".join(lines)


def build_sshd_maxstartups_command() -> str:
    """Build idempotent command to set `MaxStartups 100:30:200` on burst node sshd."""
    return (
        "set -euo pipefail\n"
        "SUDO=''\n"
        "if [ \"$(id -u)\" -ne 0 ]; then\n"
        "  if command -v sudo >/dev/null 2>&1 && sudo -n true 2>/dev/null; then SUDO='sudo -n'; else echo SSHD_SKIPPED_NO_ROOT; exit 0; fi\n"
        "fi\n"
        "if [ -d /etc/ssh/sshd_config.d ]; then\n"
        "  printf 'MaxStartups 100:30:200\\n' | $SUDO tee /etc/ssh/sshd_config.d/99-maxstartups.conf >/dev/null\n"
        "fi\n"
        "if [ -f /etc/ssh/sshd_config ]; then\n"
        "  if $SUDO grep -qE '^\\s*MaxStartups\\b' /etc/ssh/sshd_config; then\n"
        "    $SUDO sed -i -E 's/^\\s*MaxStartups\\b.*/MaxStartups 100:30:200/' /etc/ssh/sshd_config\n"
        "  else\n"
        "    printf '\\nMaxStartups 100:30:200\\n' | $SUDO tee -a /etc/ssh/sshd_config >/dev/null\n"
        "  fi\n"
        "fi\n"
        "$SUDO sshd -t\n"
        "$SUDO systemctl reload sshd 2>/dev/null || $SUDO systemctl reload ssh 2>/dev/null || $SUDO service ssh reload 2>/dev/null || true\n"
        "echo SSHD_MAXSTARTUPS_OK\n"
    )


def build_transfer_waves(stacks: list[str]) -> list[dict[str, Any]]:
    """Build ordered wave transfer plan filtered by selected stacks."""
    stack_set = set(stacks)
    waves: list[dict[str, Any]] = []
    for spec in STACK_WAVE_SPECS:
        if spec["wave"] in ("Wave-1", "Wave-2A"):
            if not (stack_set & set(spec["stacks"])):
                continue
            waves.append({
                "wave": spec["wave"],
                "label": spec["label"],
                "stacks": [s for s in spec["stacks"] if s in stack_set],
                "items": list(spec["items"]),
            })
        else:
            active_stacks = [s for s in spec["stacks"] if s in stack_set]
            if not active_stacks:
                continue
            items: list[dict[str, Any]] = []
            for st in active_stacks:
                items.extend(spec["items_by_stack"][st])
            items.append(spec["hf_item"])
            waves.append({
                "wave": spec["wave"],
                "label": spec["label"],
                "stacks": active_stacks,
                "items": items,
            })
    return waves


def build_wave_item_command(
    item: dict[str, Any],
    transfer_host: str,
    target_user: str,
    target_port: int,
    identity_file: str | None = None,
) -> str:
    """Build `tar -chf - | zstd -T4 -1 | ssh` dereferencing transfer command from seed-host to burst."""
    dst_path = item["dst"]
    dst_parent = str(Path(dst_path).parent)
    dst_name = Path(dst_path).name
    candidates = " ".join(shlex.quote(c) for c in item["seed_candidates"])
    ssh_opts = [
        "-o", "BatchMode=yes",
        "-o", "StrictHostKeyChecking=accept-new",
        "-o", "ConnectTimeout=15",
        "-p", str(int(target_port)),
    ]
    if identity_file:
        ssh_opts.extend(["-i", identity_file])
    ssh_target = f"{target_user}@{transfer_host}"
    remote_unpack = f"mkdir -p {shlex.quote(dst_parent)} && zstd -d -T4 | tar -xf - -C {shlex.quote(dst_parent)}"
    ssh_cmd = "ssh " + " ".join(shlex.quote(o) for o in ssh_opts) + f" {shlex.quote(ssh_target)} {shlex.quote(remote_unpack)}"

    # Dereference symlinks (`-h`) so HF/Xet snapshot blobs materialize cleanly without dangling links.
    # If source directory name differs from canonical dst_name, transform top-level dir cleanly.
    return (
        "set -euo pipefail; "
        f"SRC=''; for c in {candidates}; do if [ -e \"$c\" ]; then SRC=\"$c\"; break; fi; done; "
        f"if [ -z \"$SRC\" ]; then echo MISSING_SEED_PATH:{shlex.quote(dst_path)} >&2; exit 3; fi; "
        "SRC_PARENT=$(dirname \"$SRC\"); SRC_BASE=$(basename \"$SRC\"); "
        f"if [ \"$SRC_BASE\" = {shlex.quote(dst_name)} ]; then "
        "  tar -chf - -C \"$SRC_PARENT\" \"$SRC_BASE\"; "
        "else "
        f"  tar -chf - --transform=\"s|^$SRC_BASE|{dst_name}|\" -C \"$SRC_PARENT\" \"$SRC_BASE\"; "
        "fi | zstd -T4 -1 | " + ssh_cmd
    )


def check_broken_symlinks_output(find_output: str) -> list[str]:
    """Return sorted list of broken symlinks from `find -xtype l` output."""
    return sorted({ln.strip() for ln in find_output.splitlines() if ln.strip()})


def build_preflight_commands(stacks: list[str], work_host: str, alias: str) -> dict[str, str]:
    """Build exact remote pre-flight verification commands for the burst node."""
    roots = " ".join(shlex.quote(r) for r in SYMLINK_CHECK_ROOTS)
    cmds: dict[str, str] = {
        "broken_symlinks": f"find {roots} -xtype l 2>/dev/null || true",
        "hf_cache_symlink": (
            "[ -L /data/dongli/hf_cache ] && "
            "[ \"$(readlink -f /data/dongli/hf_cache)\" = \"$(readlink -f /data/cache/hf)\" ] && "
            "echo HF_SYMLINK_OK"
        ),
        "nvidia_smi": "nvidia-smi --query-gpu=index,name,memory.total --format=csv,noheader",
    }
    if "md" in stacks:
        cmds["openmm_cuda"] = (
            "/data/miniforge3/envs/mtgase_md/bin/python -c "
            "\"import openmm; assert openmm.Platform.getPlatformByName('CUDA') is not None; print('OPENMM_CUDA_OK')\""
        )
    if "af3" in stacks:
        cmds["af3_jax"] = (
            "/data/miniforge3/envs/af3/bin/python -c "
            "\"import jax; devs=[d for d in jax.devices() if d.platform=='gpu']; assert devs; print('AF3_JAX_OK', len(devs))\""
        )
    if "rfd4" in stacks:
        cmds["rfd4_torch"] = (
            "/data/miniforge3/envs/rfd4/bin/python -c "
            "\"import torch; assert torch.cuda.is_available(); print('RFD4_TORCH_OK', torch.cuda.device_count())\""
        )
    if "mpnn" in stacks:
        cmds["mpnn_torch"] = (
            "/data/miniforge3/envs/mpnn/bin/python -c "
            "\"import torch; assert torch.cuda.is_available(); print('MPNN_TORCH_OK', torch.cuda.device_count())\""
        )
    # Also record canonical rsync -aL probe templates for audit visibility.
    probe_remote = f"/tmp/.burst_rsync_probe_{alias}.txt"
    cmds["rsync_prd_to_burst_template"] = f"rsync -aL <local_probe> {alias}:{probe_remote}"
    cmds["rsync_work_from_burst_template"] = (
        f"ssh -o BatchMode=yes {shlex.quote(work_host)} "
        f"\"rsync -aL {shlex.quote(alias)}:{shlex.quote(probe_remote)} {shlex.quote(probe_remote)}\""
    )
    return cmds


def register_burst_host(
    registry_path: Path,
    alias: str,
    hostname: str,
    port: int,
    user: str,
    gpu_count: int,
    lan_ip: str | None,
    stacks: list[str],
) -> dict[str, Any]:
    """Atomically register burst host in `fleet_registry.json`."""
    reg = load_json_safe(registry_path, {"systemd_services": [], "hosts": {}})
    hosts = reg.setdefault("hosts", {})
    if not isinstance(hosts, dict):
        hosts = {}
        reg["hosts"] = hosts
    hosts[alias] = {
        "ssh_target": alias,
        "hostname": hostname,
        "port": int(port),
        "user": user,
        "lan_ip": lan_ip,
        "ephemeral_burst": True,
        "stacks": list(stacks),
        "authorized_gpus": list(range(max(0, int(gpu_count)))),
        "idle_util_pct": 5,
        "idle_s": 20,
        "alert_on_idle": True,
        "free_mem_mib": 1000,
        "registered_at_utc": _utc_now_iso(),
    }
    atomic_write_json(registry_path, reg)
    return reg


def _run_cmd(cmd: list[str], *, check: bool = True, timeout: int | None = None, input_text: str | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, input=input_text, capture_output=True, text=True, check=check, timeout=timeout)


def _ssh_cmd_list(target: str, remote_cmd: str, *, port: int = 22, identity_file: str | None = None) -> list[str]:
    cmd = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15", "-o", "StrictHostKeyChecking=accept-new", "-p", str(int(port))]
    if identity_file:
        cmd.extend(["-i", identity_file])
    cmd.extend([target, remote_cmd])
    return cmd


def _build_dry_run_report(args: argparse.Namespace, stacks: list[str], waves: list[dict[str, Any]]) -> dict[str, Any]:
    transfer_host = args.lan_ip or args.hostname
    wave_plans = []
    for w in waves:
        wave_plans.append({
            "wave": w["wave"],
            "label": w["label"],
            "stacks": w["stacks"],
            "status": "DRY_RUN",
            "bytes_transferred": 0,
            "duration_s": 0.0,
            "mb_per_s": 0.0,
            "commands": [
                build_wave_item_command(item, transfer_host, args.user, args.port, args.identity_file)
                for item in w["items"]
            ],
        })
    return {
        "status": "DRY_RUN",
        "dry_run": True,
        "alias": args.alias,
        "hostname": args.hostname,
        "port": int(args.port),
        "user": args.user,
        "seed_host": args.seed_host,
        "work_host": args.work_host,
        "lan_ip": args.lan_ip or "<auto-detect-at-runtime>",
        "stacks": stacks,
        "ssh_host_block": render_ssh_host_block(args.alias, args.hostname, args.user, args.port, args.identity_file),
        "storage_setup_command": build_storage_setup_command("<largest-mount>"),
        "sshd_maxstartups_command": build_sshd_maxstartups_command(),
        "waves": wave_plans,
        "preflight_commands": build_preflight_commands(stacks, args.work_host, args.alias),
        "registry": str(args.registry) if args.registry else None,
        "total_duration_s": 0.0,
        "timestamp_utc": _utc_now_iso(),
    }


def _setup_ssh_and_keys(args: argparse.Namespace) -> None:
    direct_target = f"{args.user}@{args.hostname}"
    # 1. Verify passwordless prd-ai -> burst
    _run_cmd(_ssh_cmd_list(direct_target, "echo PRD_SSH_OK", port=args.port, identity_file=args.identity_file), timeout=30)

    # 2. Collect work + seed public keys and install idempotently on burst
    pub_keys: list[str] = []
    for key_host in dict.fromkeys([args.work_host, args.seed_host]):
        res = _run_cmd(_ssh_cmd_list(key_host, "cat ~/.ssh/*.pub 2>/dev/null || true"), check=False, timeout=20)
        if res.returncode == 0 and res.stdout.strip():
            pub_keys.extend(res.stdout.splitlines())
    if pub_keys:
        existing_res = _run_cmd(
            _ssh_cmd_list(direct_target, "cat ~/.ssh/authorized_keys 2>/dev/null || true", port=args.port, identity_file=args.identity_file),
            timeout=20,
        )
        merged_keys = dedupe_authorized_keys(existing_res.stdout, pub_keys)
        install_cmd = (
            "mkdir -p ~/.ssh && chmod 700 ~/.ssh && "
            "cat > ~/.ssh/authorized_keys && chmod 600 ~/.ssh/authorized_keys"
        )
        _run_cmd(
            _ssh_cmd_list(direct_target, install_cmd, port=args.port, identity_file=args.identity_file),
            input_text=merged_keys,
            timeout=20,
        )

    # 3. Update local (prd-ai) ~/.ssh/config idempotently
    local_cfg_path = Path(args.ssh_config_local).expanduser()
    local_cfg_path.parent.mkdir(parents=True, exist_ok=True)
    local_existing = local_cfg_path.read_text(encoding="utf-8") if local_cfg_path.exists() else ""
    local_updated = upsert_ssh_config(local_existing, args.alias, args.hostname, args.user, args.port, args.identity_file)
    local_cfg_path.write_text(local_updated, encoding="utf-8")
    os.chmod(local_cfg_path, 0o600)

    # 4. Update work ~/.ssh/config idempotently
    work_cfg_res = _run_cmd(
        _ssh_cmd_list(args.work_host, f"cat {shlex.quote(args.ssh_config_work)} 2>/dev/null || true"),
        timeout=20,
    )
    work_updated = upsert_ssh_config(work_cfg_res.stdout, args.alias, args.hostname, args.user, args.port, args.identity_file)
    write_work_cmd = (
        "mkdir -p ~/.ssh && chmod 700 ~/.ssh && "
        f"cat > {shlex.quote(args.ssh_config_work)} && chmod 600 {shlex.quote(args.ssh_config_work)}"
    )
    _run_cmd(_ssh_cmd_list(args.work_host, write_work_cmd), input_text=work_updated, timeout=20)

    # 5. Verify work -> alias passwordless SSH & raise sshd MaxStartups
    _run_cmd(_ssh_cmd_list(args.work_host, f"ssh -o BatchMode=yes -o StrictHostKeyChecking=accept-new {shlex.quote(args.alias)} echo WORK_TO_BURST_OK"), timeout=30)
    _run_cmd(_ssh_cmd_list(args.alias, build_sshd_maxstartups_command()), timeout=30)


def _setup_storage_and_detect_lan(args: argparse.Namespace) -> tuple[dict[str, Any], str | None, str]:
    df_res = _run_cmd(_ssh_cmd_list(args.alias, "df -PB1 -T"), timeout=20)
    largest = select_largest_mount(df_res.stdout)
    _run_cmd(_ssh_cmd_list(args.alias, build_storage_setup_command(largest["mount"])), timeout=30)

    if args.lan_ip:
        return largest, args.lan_ip, args.lan_ip

    ip_res = _run_cmd(_ssh_cmd_list(args.alias, "ip -4 -o addr show"), timeout=20)
    candidates = select_preferred_lan_ips(ip_res.stdout)
    for cand in candidates:
        probe = _run_cmd(
            _ssh_cmd_list(
                args.seed_host,
                f"ssh -o BatchMode=yes -o StrictHostKeyChecking=accept-new -o ConnectTimeout=4 -p {int(args.port)} {shlex.quote(args.user + '@' + cand)} echo LAN_OK",
            ),
            check=False,
            timeout=15,
        )
        if probe.returncode == 0 and "LAN_OK" in probe.stdout:
            return largest, cand, cand
    return largest, None, args.hostname


def _run_waves(args: argparse.Namespace, waves: list[dict[str, Any]], transfer_host: str) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for wave in waves:
        t0 = time.monotonic()
        wave_bytes = 0
        for item in wave["items"]:
            cmd = build_wave_item_command(item, transfer_host, args.user, args.port, args.identity_file)
            _run_cmd(_ssh_cmd_list(args.seed_host, cmd), timeout=3600)
            sz_res = _run_cmd(
                _ssh_cmd_list(args.alias, f"du -sb {shlex.quote(item['dst'])} | awk '{{print $1}}'"),
                check=False,
                timeout=60,
            )
            if sz_res.returncode == 0 and sz_res.stdout.strip().isdigit():
                wave_bytes += int(sz_res.stdout.strip())
        dt = max(0.001, time.monotonic() - t0)
        mb_s = round((wave_bytes / 1e6) / dt, 2)
        results.append({
            "wave": wave["wave"],
            "label": wave["label"],
            "stacks": wave["stacks"],
            "status": "DONE",
            "bytes_transferred": wave_bytes,
            "duration_s": round(dt, 2),
            "mb_per_s": mb_s,
        })
        if wave["wave"] == "Wave-1":
            print(f"[WAVE_DONE] Wave-1 MD ready ({mb_s} MB/s) — zero-idle backfill authorized.", file=sys.stderr, flush=True)
    return results


def _run_preflight(args: argparse.Namespace, stacks: list[str]) -> dict[str, Any]:
    cmds = build_preflight_commands(stacks, args.work_host, args.alias)

    # 1. Zero broken symlinks
    sym_res = _run_cmd(_ssh_cmd_list(args.alias, cmds["broken_symlinks"]), timeout=120)
    broken = check_broken_symlinks_output(sym_res.stdout)
    if broken:
        raise RuntimeError(f"Broken symlinks detected ({len(broken)}): {broken[:10]}")

    # 2. Compatibility symlink /data/dongli/hf_cache -> /data/cache/hf
    _run_cmd(_ssh_cmd_list(args.alias, cmds["hf_cache_symlink"]), timeout=20)

    # 3. GPU count
    gpu_res = _run_cmd(_ssh_cmd_list(args.alias, cmds["nvidia_smi"]), timeout=30)
    gpu_lines = [ln.strip() for ln in gpu_res.stdout.splitlines() if ln.strip()]
    if not gpu_lines:
        raise RuntimeError("nvidia-smi returned 0 GPUs on burst node.")

    # 4. Stack runtime probes
    checks: dict[str, str] = {"hf_cache_symlink": "OK"}
    for key in ("openmm_cuda", "af3_jax", "rfd4_torch", "mpnn_torch"):
        if key in cmds:
            res = _run_cmd(_ssh_cmd_list(args.alias, cmds[key]), timeout=120)
            checks[key] = res.stdout.strip().splitlines()[-1]

    # 5. Live 1-file rsync round-trip test (prd-ai -> burst and work <- burst)
    probe_token = f"BURST_PROBE_{args.alias}_{int(time.time())}"
    remote_probe = f"/tmp/.burst_rsync_probe_{args.alias}.txt"
    with tempfile.TemporaryDirectory() as tmpdir:
        local_probe = Path(tmpdir) / "probe.txt"
        local_probe.write_text(probe_token + "\n", encoding="utf-8")
        _run_cmd(["rsync", "-aL", str(local_probe), f"{args.alias}:{remote_probe}"], timeout=30)
        work_pull = (
            f"rsync -aL {shlex.quote(args.alias)}:{shlex.quote(remote_probe)} {shlex.quote(remote_probe)} && "
            f"cat {shlex.quote(remote_probe)} && rm -f {shlex.quote(remote_probe)}"
        )
        pull_res = _run_cmd(_ssh_cmd_list(args.work_host, work_pull), timeout=30)
        if probe_token not in pull_res.stdout:
            raise RuntimeError("Live 1-file rsync round-trip work <- burst failed checksum/content check.")
        _run_cmd(_ssh_cmd_list(args.alias, f"rm -f {shlex.quote(remote_probe)}"), check=False, timeout=20)
    checks["rsync_roundtrip"] = "OK"

    return {"broken_symlinks_count": 0, "gpu_count": len(gpu_lines), "gpus": gpu_lines, "checks": checks}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--alias", required=True, help="SSH alias for the burst node (e.g. <burst_alias>)")
    ap.add_argument("--hostname", required=True, help="Public IP or hostname of the burst node")
    ap.add_argument("--port", type=int, default=22, help="SSH port (default: 22)")
    ap.add_argument("--user", default="dongli", help="SSH username on burst node (default: dongli)")
    ap.add_argument("--seed-host", default="cloud", help="Source host holding warm caches/envs (default: cloud)")
    ap.add_argument("--work-host", default="work", help="Persistent storage/work host (default: work)")
    ap.add_argument("--identity-file", default=None, help="Optional SSH IdentityFile path")
    ap.add_argument("--stacks", default="md,af3,rfd4,mpnn", help="Comma-separated stacks (md,af3,rfd4,mpnn)")
    ap.add_argument("--registry", type=Path, default=None, help="Optional fleet_registry.json to register node")
    ap.add_argument("--out-timing-json", type=Path, default=None, help="Optional path to write JSON timing report")
    ap.add_argument("--ssh-config-local", default="~/.ssh/config", help="Local SSH config path")
    ap.add_argument("--ssh-config-work", default="~/.ssh/config", help="Remote SSH config path on --work-host")
    ap.add_argument("--lan-ip", default=None, help="Optional override for same-provider LAN IP")
    ap.add_argument("--dry-run", action="store_true", help="Print plan and timing skeleton without touching remote hosts")
    args = ap.parse_args(argv)

    stacks = parse_stacks(args.stacks)
    waves = build_transfer_waves(stacks)

    if args.dry_run:
        report = _build_dry_run_report(args, stacks, waves)
        if args.out_timing_json:
            atomic_write_json(args.out_timing_json, report)
        print(json.dumps(report, indent=2))
        return 0

    t_start = time.monotonic()
    _setup_ssh_and_keys(args)
    largest_mount, lan_ip, transfer_host = _setup_storage_and_detect_lan(args)
    wave_results = _run_waves(args, waves, transfer_host)
    preflight = _run_preflight(args, stacks)

    if args.registry:
        register_burst_host(
            args.registry,
            alias=args.alias,
            hostname=args.hostname,
            port=args.port,
            user=args.user,
            gpu_count=preflight["gpu_count"],
            lan_ip=lan_ip,
            stacks=stacks,
        )

    report = {
        "status": "READY",
        "dry_run": False,
        "alias": args.alias,
        "hostname": args.hostname,
        "port": int(args.port),
        "user": args.user,
        "seed_host": args.seed_host,
        "work_host": args.work_host,
        "lan_ip": lan_ip,
        "transfer_host": transfer_host,
        "largest_mount": largest_mount,
        "stacks": stacks,
        "waves": wave_results,
        "verification": preflight,
        "registry": str(args.registry) if args.registry else None,
        "total_duration_s": round(time.monotonic() - t_start, 2),
        "timestamp_utc": _utc_now_iso(),
    }
    if args.out_timing_json:
        atomic_write_json(args.out_timing_json, report)
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
