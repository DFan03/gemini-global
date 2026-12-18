"""Unit tests for the global zero-token fleet_watchdog.py."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import fleet_watchdog as fw  # noqa: E402


def test_cli_once_outputs_compact_json_and_persists_state(tmp_path: Path) -> None:
    qdir = tmp_path / "queue"
    for sub in ("pending", "running", "done", "failed"):
        (qdir / sub).mkdir(parents=True)
    (qdir / "pending" / "task1.json").write_text("{}", encoding="utf-8")

    reg = {
        "systemd_services": [],
        "hosts": {},
        "colab_pool": {"queue_dir": str(qdir), "queue_low_threshold": 5},
    }
    reg_path = tmp_path / "fleet_registry.json"
    state_path = tmp_path / "state.json"
    reg_path.write_text(json.dumps(reg), encoding="utf-8")

    # First --once establishes baseline without firing QUEUE_LOW? Wait: pending=1 <= 5 triggers QUEUE_LOW once!
    res = subprocess.run(
        [
            sys.executable,
            str(SCRIPTS_DIR / "fleet_watchdog.py"),
            "--registry",
            str(reg_path),
            "--state-file",
            str(state_path),
            "--once",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    snap1 = json.loads(res.stdout)
    assert snap1["colab_pool"]["pending"] == 1
    assert any(ev["type"] == "QUEUE_LOW" for ev in snap1["events"])
    assert state_path.exists()

    # Second --once with unchanged queue has zero duplicate QUEUE_LOW events and trigger == ONCE.
    res2 = subprocess.run(
        [
            sys.executable,
            str(SCRIPTS_DIR / "fleet_watchdog.py"),
            "--registry",
            str(reg_path),
            "--state-file",
            str(state_path),
            "--once",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    snap2 = json.loads(res2.stdout)
    assert snap2["trigger"] == "ONCE"
    assert snap2["events"] == []


def test_build_ssh_command_single_and_nested_jump() -> None:
    assert fw.build_ssh_command("local", {}, "echo ok") == ["bash", "-lc", "echo ok"]
    assert fw.build_ssh_command("work", {}, "nvidia-smi") == [
        "ssh",
        "-o",
        "BatchMode=yes",
        "-o",
        "ConnectTimeout=10",
        "work",
        "nvidia-smi",
    ]
    cmd = fw.build_ssh_command("cloud", {"ssh_via": "work"}, "nvidia-smi")
    assert cmd[:6] == ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "work"]
    assert "ssh -o BatchMode=yes -o ConnectTimeout=10 cloud nvidia-smi" in cmd[6]


def test_service_down_and_crash_loop(monkeypatch: pytest.MonkeyPatch) -> None:
    statuses = {
        "svc-a.service": {
            "unit": "svc-a.service",
            "active_state": "failed",
            "sub_state": "failed",
            "main_pid": 0,
            "n_restarts": 1,
            "is_active": False,
        },
        "svc-b.service": {
            "unit": "svc-b.service",
            "active_state": "active",
            "sub_state": "running",
            "main_pid": 1234,
            "n_restarts": 0,
            "is_active": True,
        },
    }
    monkeypatch.setattr(fw, "probe_systemd_service", lambda u: dict(statuses[u]))

    reg = {
        "systemd_services": [
            {"unit": "svc-a.service", "auto_restart": True, "crash_loop_restarts": 3},
            {"unit": "svc-b.service", "auto_restart": True, "crash_loop_restarts": 3},
        ]
    }
    state: dict = {}

    snap1 = fw.poll_once(reg, state, now=1000.0)
    down1 = [e for e in snap1["events"] if e["type"] == "SERVICE_DOWN"]
    assert len(down1) == 1
    assert down1[0]["unit"] == "svc-a.service"
    assert down1[0]["auto_restart"] is True

    # Already alerted while still failed -> no duplicate alert.
    snap2 = fw.poll_once(reg, state, now=1060.0)
    assert snap2["events"] == []

    # svc-a recovers; svc-b jumps by 4 restarts -> crash_loop alert.
    statuses["svc-a.service"] = {
        "unit": "svc-a.service",
        "active_state": "active",
        "sub_state": "running",
        "main_pid": 2222,
        "n_restarts": 1,
        "is_active": True,
    }
    statuses["svc-b.service"]["n_restarts"] = 4
    snap3 = fw.poll_once(reg, state, now=1120.0)
    down3 = [e for e in snap3["events"] if e["type"] == "SERVICE_DOWN"]
    assert len(down3) == 1
    assert down3[0]["unit"] == "svc-b.service"
    assert down3[0]["reason"] == "crash_loop"


def test_gpu_idle_with_work_respects_idle_s_and_pending(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    qdir = tmp_path / "q"
    for sub in ("pending", "running", "done", "failed"):
        (qdir / sub).mkdir(parents=True)
    for i in range(6):
        (qdir / "pending" / f"j{i}.json").write_text("{}", encoding="utf-8")

    gpu_util = 2
    monkeypatch.setattr(
        fw,
        "probe_host",
        lambda host, cfg, logs: {
            "gpus": {"0": {"util_pct": gpu_util, "mem_mib": 1200, "pids": [99], "pids_count": 1}},
            "logs": {},
        },
    )

    reg = {
        "hosts": {"work": {"authorized_gpus": [0], "idle_util_pct": 5, "idle_s": 300}},
        "colab_pool": {"queue_dir": str(qdir), "queue_low_threshold": 5},
    }
    state: dict = {}

    # t=1000: idle starts, elapsed=0 < 300 -> no event.
    snap1 = fw.poll_once(reg, state, now=1000.0)
    assert snap1["events"] == []

    # t=1200: elapsed=200 < 300 -> still no event.
    snap2 = fw.poll_once(reg, state, now=1200.0)
    assert snap2["events"] == []

    # t=1310: elapsed=310 >= 300 & pending=6 > 0 -> GPU_IDLE_WITH_WORK!
    snap3 = fw.poll_once(reg, state, now=1310.0)
    assert [e["type"] for e in snap3["events"]] == ["GPU_IDLE_WITH_WORK"]
    assert snap3["events"][0]["host"] == "work"
    assert snap3["events"][0]["gpu"] == 0
    assert snap3["events"][0]["pending"] == 6

    # Busy resets timer; idle again without pending work does NOT alert.
    gpu_util = 85
    fw.poll_once(reg, state, now=1370.0)
    for p in (qdir / "pending").glob("*.json"):
        p.unlink()
    gpu_util = 1
    fw.poll_once(reg, state, now=1400.0)
    snap_no_work = fw.poll_once(reg, state, now=1800.0)
    assert all(e["type"] != "GPU_IDLE_WITH_WORK" for e in snap_no_work["events"])


def test_free_gpu_detected_and_forbidden_gpus_ignored(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        fw,
        "probe_host",
        lambda host, cfg, logs: {
            "gpus": {
                "0": {"util_pct": 88, "mem_mib": 12000, "pids": [101], "pids_count": 1},
                "2": {"util_pct": 0, "mem_mib": 400, "pids": [], "pids_count": 0},
                # Forbidden GPU 3 looks completely free, and is even listed in watch_for_free_gpus to test hard override.
                "3": {"util_pct": 0, "mem_mib": 100, "pids": [], "pids_count": 0},
            },
            "logs": {},
        },
    )

    reg = {
        "hosts": {
            "cloud": {
                "ssh_via": "work",
                "authorized_gpus": [0, 3],
                "watch_for_free_gpus": [2, 3],
                "forbidden_gpus": [3],
                "free_mem_mib": 1000,
            }
        }
    }
    state: dict = {}
    snap = fw.poll_once(reg, state, now=2000.0)

    free_evs = [e for e in snap["events"] if e["type"] == "FREE_GPU_DETECTED"]
    assert len(free_evs) == 1
    assert free_evs[0]["gpu"] == 2
    assert "3" not in snap["hosts"]["cloud"]["gpus"]
    assert snap["hosts"]["cloud"]["forbidden_gpus_skipped"] == [3]


def test_colab_failed_delta_only_and_dropped_and_drained(tmp_path: Path) -> None:
    status_path = tmp_path / "pool_status.json"
    qdir = tmp_path / "q"
    for sub in ("pending", "running", "done", "failed"):
        (qdir / sub).mkdir(parents=True)

    def write_state(pending: int, running: int, failed: int, slots: int) -> None:
        for sub in ("pending", "running", "failed"):
            for f in (qdir / sub).glob("*.json"):
                f.unlink()
        for i in range(pending):
            (qdir / "pending" / f"p{i}.json").write_text("{}", encoding="utf-8")
        for i in range(running):
            (qdir / "running" / f"r{i}.json").write_text("{}", encoding="utf-8")
        for i in range(failed):
            (qdir / "failed" / f"f{i}.json").write_text("{}", encoding="utf-8")
        status_path.write_text(
            json.dumps({"active_slots": [{"slot_name": f"s{i}"} for i in range(slots)]}),
            encoding="utf-8",
        )

    reg = {
        "colab_pool": {
            "pool_status_path": str(status_path),
            "queue_dir": str(qdir),
            "queue_low_threshold": 3,
        }
    }
    state: dict = {}

    # Initial poll: pre-existing failed=1 should NOT trigger COLAB_FAILED (delta-only baseline).
    write_state(pending=10, running=2, failed=1, slots=2)
    snap1 = fw.poll_once(reg, state, now=3000.0)
    assert snap1["events"] == []

    # Same failed=1 -> still no COLAB_FAILED.
    snap2 = fw.poll_once(reg, state, now=3060.0)
    assert snap2["events"] == []

    # failed=1 -> 2 and slots 2 -> 1 -> fires COLAB_FAILED (delta=1) and COLAB_DROPPED (dropped=1).
    write_state(pending=8, running=1, failed=2, slots=1)
    snap3 = fw.poll_once(reg, state, now=3120.0)
    types3 = {e["type"]: e for e in snap3["events"]}
    assert types3["COLAB_FAILED"]["delta"] == 1
    assert types3["COLAB_DROPPED"]["dropped"] == 1

    # Drain queue -> QUEUE_DRAINED fires once.
    write_state(pending=0, running=0, failed=2, slots=1)
    snap4 = fw.poll_once(reg, state, now=3180.0)
    assert [e["type"] for e in snap4["events"]] == ["QUEUE_DRAINED"]


def test_job_stalled_and_heartbeat(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    log_file = tmp_path / "worker.log"
    log_file.write_text("step 1\n", encoding="utf-8")
    os.utime(log_file, (1000.0, 1000.0))

    monkeypatch.setattr(
        fw,
        "probe_systemd_service",
        lambda u: {
            "unit": u,
            "active_state": "active",
            "sub_state": "running",
            "main_pid": 555,
            "n_restarts": 0,
            "is_active": True,
        },
    )

    reg = {
        "systemd_services": [{"unit": "worker.service", "auto_restart": True}],
        "watch_logs": [{"name": "worker_log", "host": "local", "path": str(log_file), "service": "worker.service"}],
    }
    state: dict = {"last_heartbeat_ts": 1000.0}

    # Log mtime=1000, now=1700 (>600s stall_s) -> JOB_STALLED.
    snap1 = fw.poll_once(reg, state, stall_s=600.0, heartbeat_s=3600.0, now=1700.0)
    assert [e["type"] for e in snap1["events"]] == ["JOB_STALLED"]

    # Same stalled mtime does not repeat; advance mtime -> healthy.
    os.utime(log_file, (4500.0, 4500.0))
    snap2 = fw.poll_once(reg, state, stall_s=600.0, heartbeat_s=3600.0, now=4550.0)
    assert snap2["events"] == []

    # Now at t=4650 (4650 - 1000 >= 3600) with no events -> HEARTBEAT!
    snap3 = fw.poll_once(reg, state, stall_s=600.0, heartbeat_s=3600.0, now=4650.0)
    assert snap3["trigger"] == "HEARTBEAT"
    assert [e["type"] for e in snap3["events"]] == ["HEARTBEAT"]
