"""Unit tests for global burst-node bootstrap, release, and portability contracts."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import bootstrap_burst_node as bbn  # noqa: E402
import fleet_watchdog as fw  # noqa: E402
import release_burst_node as rbn  # noqa: E402


def test_dry_run_plan_generation_and_json_report(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def _forbid_subprocess(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("subprocess.run must never execute during --dry-run")

    monkeypatch.setattr(subprocess, "run", _forbid_subprocess)
    timing_out = tmp_path / "timing.json"
    res_rc = bbn.main([
        "--alias", "burst1",
        "--hostname", "203.0.113.10",
        "--port", "22022",
        "--user", "dongli",
        "--seed-host", "cloud",
        "--work-host", "work",
        "--stacks", "md,af3,rfd4,mpnn",
        "--out-timing-json", str(timing_out),
        "--dry-run",
    ])
    assert res_rc == 0
    report = json.loads(timing_out.read_text(encoding="utf-8"))
    assert report["status"] == "DRY_RUN"
    assert report["dry_run"] is True
    assert [w["wave"] for w in report["waves"]] == ["Wave-1", "Wave-2A", "Wave-2B"]
    assert report["waves"][0]["stacks"] == ["md"]
    assert report["waves"][1]["stacks"] == ["af3"]
    assert report["waves"][2]["stacks"] == ["rfd4", "mpnn"]

    all_cmds = [cmd for w in report["waves"] for cmd in w["commands"]]
    assert any("tar -chf -" in c and "zstd -T4 -1" in c for c in all_cmds)
    assert any("/data/cache/hf" in c for c in all_cmds)
    assert "ln -sfn /data/cache/hf /data/dongli/hf_cache" in report["storage_setup_command"]
    assert "MaxStartups 100:30:200" in report["sshd_maxstartups_command"]
    assert "rsync -aL" in report["preflight_commands"]["rsync_prd_to_burst_template"]
    assert "rsync -aL" in report["preflight_commands"]["rsync_work_from_burst_template"]


def test_ssh_config_idempotency_on_temp_file(tmp_path: Path) -> None:
    cfg_path = tmp_path / "ssh_config"
    initial = (
        "# Existing header\n"
        "Host work\n"
        "    HostName 192.168.0.59\n"
        "    User dongli\n"
    )
    cfg_path.write_text(initial, encoding="utf-8")

    first = bbn.upsert_ssh_config(
        cfg_path.read_text(encoding="utf-8"),
        alias="burst1",
        hostname="203.0.113.10",
        user="dongli",
        port=2222,
    )
    second = bbn.upsert_ssh_config(
        first,
        alias="burst1",
        hostname="203.0.113.10",
        user="dongli",
        port=2222,
    )
    assert first == second
    assert first.count("Host burst1") == 1
    assert "Host work" in first
    assert "IdentitiesOnly yes" in first
    assert "ConnectTimeout 15" in first
    assert "ServerAliveInterval 30" in first

    # Updating hostname/port replaces cleanly without leaving stale entries.
    updated = bbn.upsert_ssh_config(
        second,
        alias="burst1",
        hostname="203.0.113.99",
        user="dongli",
        port=3333,
    )
    assert updated.count("Host burst1") == 1
    assert "HostName 203.0.113.99" in updated
    assert "203.0.113.10" not in updated
    assert "Port 3333" in updated


def test_compatibility_symlink_and_dereference_commands() -> None:
    storage_cmd = bbn.build_storage_setup_command("/mnt/nvme0")
    assert "ln -sfn /mnt/nvme0/data /data" in storage_cmd
    assert "ln -sfn /data/cache/hf /data/dongli/hf_cache" in storage_cmd

    preflight = bbn.build_preflight_commands(["md", "af3"], "work", "burst1")
    assert "readlink -f /data/dongli/hf_cache" in preflight["hf_cache_symlink"]
    assert "readlink -f /data/cache/hf" in preflight["hf_cache_symlink"]
    assert "-xtype l" in preflight["broken_symlinks"]
    assert "openmm_cuda" in preflight
    assert "af3_jax" in preflight
    assert "rfd4_torch" not in preflight

    wave_cmd = bbn.build_wave_item_command(
        {"dst": "/data/cache/hf", "seed_candidates": ["/data/cache/hf", "/data/dongli/hf_cache"]},
        transfer_host="10.0.0.42",
        target_user="dongli",
        target_port=22,
    )
    assert "tar -chf -" in wave_cmd
    assert "zstd -T4 -1" in wave_cmd
    assert "dongli@10.0.0.42" in wave_cmd


def test_broken_symlink_gate_fails_on_dangling_links(monkeypatch: pytest.MonkeyPatch) -> None:
    assert bbn.check_broken_symlinks_output("\n  \n") == []
    broken = bbn.check_broken_symlinks_output("/data/cache/hf/hub/foo/bar\n/data/cache/hf/hub/baz\n")
    assert broken == ["/data/cache/hf/hub/baz", "/data/cache/hf/hub/foo/bar"]

    class _FakeRes:
        def __init__(self, stdout: str, returncode: int = 0) -> None:
            self.stdout = stdout
            self.stderr = ""
            self.returncode = returncode

    def _fake_run(cmd: list[str], **_kwargs: object) -> _FakeRes:
        if any("-xtype l" in str(part) for part in cmd):
            return _FakeRes("/data/cache/hf/snapshots/123/model.safetensors\n")
        return _FakeRes("OK\n")

    monkeypatch.setattr(bbn, "_run_cmd", _fake_run)
    ns = bbn.argparse.Namespace(alias="burst1", work_host="work")
    with pytest.raises(RuntimeError, match="Broken symlinks detected"):
        bbn._run_preflight(ns, ["md"])


def test_select_largest_mount_and_lan_ip_and_auth_keys() -> None:
    df_out = (
        "Filesystem     Type     1B-blocks        Used    Available Use% Mounted on\n"
        "udev           devtmpfs 134217728           0    134217728   0% /dev\n"
        "tmpfs          tmpfs    268435456     1048576    267386880   1% /run\n"
        "/dev/vda1      ext4     53687091200 10737418240 42949672960 20% /\n"
        "/dev/nvme0n1   ext4     1099511627776 1073741824 1098438885376 1% /mnt/data\n"
    )
    largest = bbn.select_largest_mount(df_out)
    assert largest["mount"] == "/mnt/data"

    ip_out = (
        "1: lo    inet 127.0.0.1/8 scope host lo\n"
        "2: eth0  inet 203.0.113.10/24 brd 203.0.113.255 scope global eth0\n"
        "3: eth1  inet 192.168.10.5/24 scope global eth1\n"
        "4: eth2  inet 10.24.8.19/16 scope global eth2\n"
        "5: eth3  inet 172.16.4.2/16 scope global eth3\n"
    )
    assert bbn.select_preferred_lan_ips(ip_out) == ["10.24.8.19", "172.16.4.2", "192.168.10.5"]

    merged = bbn.dedupe_authorized_keys("ssh-ed25519 AAA1 work\n", ["ssh-ed25519 AAA1 work", "ssh-ed25519 AAA2 cloud"])
    assert merged.splitlines() == ["ssh-ed25519 AAA1 work", "ssh-ed25519 AAA2 cloud"]


def test_fleet_registry_register_and_unregister_roundtrip(tmp_path: Path) -> None:
    reg_path = tmp_path / "fleet_registry.json"
    reg_path.write_text(
        json.dumps({"systemd_services": [], "hosts": {"work": {"authorized_gpus": [0]}}}),
        encoding="utf-8",
    )

    reg_after_add = bbn.register_burst_host(
        reg_path,
        alias="burst1",
        hostname="203.0.113.10",
        port=22022,
        user="dongli",
        gpu_count=2,
        lan_ip="10.24.8.19",
        stacks=["md", "af3"],
    )
    normalized = fw.normalize_hosts(reg_after_add["hosts"])
    assert "work" in normalized
    assert normalized["burst1"]["authorized_gpus"] == [0, 1]
    assert normalized["burst1"]["ephemeral_burst"] is True
    assert normalized["burst1"]["lan_ip"] == "10.24.8.19"

    removed, reg_after_del = rbn.unregister_burst_host(reg_path, "burst1")
    assert removed is True
    assert "burst1" not in reg_after_del["hosts"]
    assert "work" in reg_after_del["hosts"]

    removed_again, _ = rbn.unregister_burst_host(reg_path, "burst1")
    assert removed_again is False


def test_release_burst_node_blocks_on_active_gpu_and_releases_when_idle(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    reg_path = tmp_path / "fleet_registry.json"
    reg_path.write_text(
        json.dumps({"systemd_services": [], "hosts": {"burst1": {"authorized_gpus": [0]}, "work": {"authorized_gpus": [0]}}}),
        encoding="utf-8",
    )

    # Case 1: Active GPU process blocks teardown.
    calls_busy: list[list[str]] = []

    def _run_busy(cmd: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        calls_busy.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout="4321, python3, 18432 MiB\n", stderr="")

    monkeypatch.setattr(subprocess, "run", _run_busy)
    rc_busy = rbn.main(["--alias", "burst1", "--registry", str(reg_path), "--units", "burst-md.service"])
    assert rc_busy == 2
    assert "burst1" in json.loads(reg_path.read_text(encoding="utf-8"))["hosts"]
    assert not any("systemctl" in c for c in calls_busy)

    # Case 2: 0 active GPU jobs -> stops units, unregisters node, fires alert & banner.
    calls_idle: list[list[str]] = []

    def _run_idle(cmd: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        calls_idle.append(cmd)
        if any("nvidia-smi" in str(part) for part in cmd):
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
        return subprocess.CompletedProcess(cmd, 0, stdout="ok\n", stderr="")

    monkeypatch.setattr(subprocess, "run", _run_idle)
    rc_idle = rbn.main([
        "--alias", "burst1",
        "--registry", str(reg_path),
        "--units", "burst-md.service,burst-af3.service",
        "--display-host", "mac",
    ])
    assert rc_idle == 0
    captured = capsys.readouterr()
    out_json = json.loads(captured.out)
    assert out_json["status"] == "RELEASE_READY"
    assert out_json["registry_removed"] is True
    assert "SAFE TO RELEASE BURST NODE: burst1" in captured.err
    assert "burst1" not in json.loads(reg_path.read_text(encoding="utf-8"))["hosts"]
    assert ["systemctl", "--user", "stop", "burst-md.service"] in calls_idle
    assert ["systemctl", "--user", "stop", "burst-af3.service"] in calls_idle
    assert any(c[:1] == ["ssh"] and "mac" in c for c in calls_idle)


def test_release_burst_node_dry_run_makes_no_changes(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    reg_path = tmp_path / "fleet_registry.json"
    reg_path.write_text(json.dumps({"hosts": {"burst1": {"authorized_gpus": [0]}}}), encoding="utf-8")

    def _forbid_subprocess(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("subprocess.run must never execute during --dry-run")

    monkeypatch.setattr(subprocess, "run", _forbid_subprocess)
    rc = rbn.main([
        "--alias", "burst1",
        "--registry", str(reg_path),
        "--units", "burst-md.service",
        "--dry-run",
    ])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "DRY_RUN"
    assert "burst1" in json.loads(reg_path.read_text(encoding="utf-8"))["hosts"]
