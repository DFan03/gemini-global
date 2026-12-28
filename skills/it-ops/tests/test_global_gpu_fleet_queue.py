#!/usr/bin/env python3
"""Unit tests for global cost-aware GPU fleet queue dispatcher (it-ops)."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest import mock

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
CONFIG_PATH = Path(__file__).resolve().parents[1] / "config" / "fleet_config.json"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import gpu_fleet_queue as gfq  # noqa: E402


def _cfg() -> dict:
    return gfq.load_json_dict(CONFIG_PATH)


def _probes(*, work_busy: bool = False, cloud0_busy: bool = False, cloud1_busy: bool = False) -> dict[str, dict]:
    return {
        "work": {
            "host": "work",
            "error": None,
            "gpus": {
                0: {
                    "index": 0,
                    "util_pct": 100 if work_busy else 0,
                    "mem_used_mib": 35000 if work_busy else 10,
                    "mem_free_mib": 46920 if work_busy else 81910,
                    "mem_total_mib": 81920,
                    "pids": [1001] if work_busy else [],
                    "pids_count": 1 if work_busy else 0,
                }
            },
        },
        "cloud": {
            "host": "cloud",
            "error": None,
            "gpus": {
                0: {
                    "index": 0,
                    "util_pct": 100 if cloud0_busy else 0,
                    "mem_used_mib": 10000 if cloud0_busy else 4,
                    "mem_free_mib": 14564 if cloud0_busy else 24560,
                    "mem_total_mib": 24564,
                    "pids": [2001] if cloud0_busy else [],
                    "pids_count": 1 if cloud0_busy else 0,
                },
                1: {
                    "index": 1,
                    "util_pct": 100 if cloud1_busy else 0,
                    "mem_used_mib": 8000 if cloud1_busy else 4,
                    "mem_free_mib": 16564 if cloud1_busy else 24560,
                    "mem_total_mib": 24564,
                    "pids": [2002] if cloud1_busy else [],
                    "pids_count": 1 if cloud1_busy else 0,
                },
                2: {"index": 2, "util_pct": 0, "mem_used_mib": 4, "mem_free_mib": 24560, "mem_total_mib": 24564, "pids": [], "pids_count": 0},
                3: {"index": 3, "util_pct": 95, "mem_used_mib": 2752, "mem_free_mib": 21812, "mem_total_mib": 24564, "pids": [3003], "pids_count": 1},
            },
        },
    }


def _colab_probe(*, enabled: bool = True, max_slots: int = 2, active_count: int = 0) -> dict:
    return {
        "enabled": enabled,
        "pool_state": "ACTIVE" if enabled else "STOPPED_BY_PI",
        "max_slots": max_slots,
        "pending_in_colab_queue": 0,
        "running_in_colab_queue": 0,
        "active_slots": [{"slot_name": f"tgfb-a100-{i+1}", "state": "RUNNING"} for i in range(active_count)],
        "forbidden_tiers": ["T4", "H100"],
        "tier_specs": _cfg()["colab_pool"]["tier_specs"],
    }


def test_md_placement_prefers_4090_then_colab_l4_then_a100(tmp_path: Path) -> None:
    cfg = _cfg()
    qdir = tmp_path / "q"
    gfq.enqueue_job(qdir, {
        "job_id": "md_1",
        "project": "mTGase",
        "job_type": "md",
        "estimated_vram_mib": 6000,
        "command": "run_md --gpu {gpu_id}",
        "colab_spec": {"task_type": "md_batch"},
        "require_option_d": False,
    })

    # When all are free: 4090 wins over L4 and A100
    plan1 = gfq.plan_assignments(cfg, qdir, _probes(), _colab_probe())
    assert plan1["would_launch"][0]["device_class"] == "RTX4090_24GB"

    # When both 4090s are busy: Colab L4 beats work A100 for MD!
    plan2 = gfq.plan_assignments(cfg, qdir, _probes(cloud0_busy=True, cloud1_busy=True), _colab_probe())
    assert plan2["would_launch"][0]["device_class"] == "COLAB_L4"

    # When 4090s are busy and Colab is disabled: backfills onto work A100
    plan3 = gfq.plan_assignments(cfg, qdir, _probes(cloud0_busy=True, cloud1_busy=True), _colab_probe(enabled=False))
    assert plan3["would_launch"][0]["device_class"] == "A100_80GB"


def test_large_af3_routed_to_a100_or_g4_and_refused_on_4090_or_l4(tmp_path: Path) -> None:
    cfg = _cfg()
    qdir = tmp_path / "q"
    gfq.enqueue_job(qdir, {
        "job_id": "af3_big",
        "project": "tgf_beta",
        "job_type": "af3",
        "estimated_vram_mib": 32000,
        "command": "run_af3 --gpu {gpu_id}",
        "colab_spec": {"task_type": "af3_batch"},
        "require_option_d": False,
    })

    # work A100 busy, cloud 4090s free (24.5 GB < 32 GB), Colab free -> MUST go to Colab A100 (or G4), NEVER 4090!
    plan1 = gfq.plan_assignments(cfg, qdir, _probes(work_busy=True), _colab_probe())
    assert plan1["would_launch"][0]["host"] == "colab"
    assert plan1["would_launch"][0]["device_class"] in ("COLAB_A100", "COLAB_G4")

    # With work A100 busy and Colab disabled -> cloud 4090s must refuse due to VRAM, leaving only busy A100!
    plan2 = gfq.plan_assignments(cfg, qdir, _probes(work_busy=True), _colab_probe(enabled=False))
    assert plan2["would_launch"] == []
    assert plan2["deferred_pending"][0]["reason"] == "ALL_FITTING_BUSY"
    assert any("cloud:0: VRAM_REFUSED" in r for r in plan2["deferred_pending"][0]["rejects"])

    # If a job is restricted to cloud-only with 32 GB -> NO_FITTING_DEVICE
    gfq.enqueue_job(qdir, {
        "job_id": "af3_cloud_too_big",
        "project": "tgf_beta",
        "job_type": "af3",
        "allowed_hosts": ["cloud"],
        "estimated_vram_mib": 32000,
        "command": "run_af3 --gpu {gpu_id}",
        "require_option_d": False,
    })
    plan3 = gfq.plan_assignments(cfg, qdir, _probes(work_busy=True), _colab_probe(enabled=False))
    by_id = {d["job_id"]: d for d in plan3["deferred_pending"]}
    assert by_id["af3_cloud_too_big"]["reason"] == "NO_FITTING_DEVICE"


def test_backfill_vs_wait_for_faster_device(tmp_path: Path) -> None:
    cfg = _cfg()
    qdir = tmp_path / "q"
    # Large runtime job where work A100 (tp=1.0) finishes in 3000s, cloud 4090 (tp=0.65) takes 4615s.
    # If work A100 will be busy for 1800s -> 1800+3000=4800s > 4615s -> BACKFILL on 4090!
    gfq.enqueue_job(qdir, {
        "job_id": "af3_med",
        "project": "tgf_beta",
        "job_type": "af3",
        "estimated_vram_mib": 16000,
        "est_runtime_s": 3000,
        "command": "run_af3 --gpu {gpu_id}",
        "require_option_d": False,
    })
    plan_backfill = gfq.plan_assignments(cfg, qdir, _probes(work_busy=True), _colab_probe(enabled=False))
    assert plan_backfill["would_launch"][0]["host"] == "cloud"
    assert "BACKFILL_SLOWER_FREE" in plan_backfill["would_launch"][0]["placement_reason"]

    # If work A100 only has 120s left -> 120+3000=3120s < 4615s -> WAIT for faster A100!
    dirs = gfq.ensure_queue_dirs(qdir)
    gfq.atomic_write_json(dirs["running"] / "work_blocker.json", {
        "job_id": "work_blocker",
        "project": "tgf_beta",
        "claimed_host": "work",
        "claimed_gpu": 0,
        "claimed_utc": "2026-12-28T01:00:00Z",
        "est_runtime_s": 120,
    })
    plan_wait = gfq.plan_assignments(
        cfg,
        qdir,
        _probes(work_busy=True),
        _colab_probe(enabled=False),
        now_ts=gfq.parse_utc("2026-12-28T01:00:00Z"),
    )
    assert plan_wait["would_launch"] == []
    assert "WAIT_FOR_FASTER_DEVICE" in plan_wait["deferred_pending"][0]["reason"]


def test_forbidden_gpus_and_tiers_never_selected(tmp_path: Path) -> None:
    cfg = _cfg()
    qdir = tmp_path / "q"
    gfq.enqueue_job(qdir, {
        "job_id": "mpnn_1",
        "project": "peptide_tag",
        "job_type": "mpnn",
        "estimated_vram_mib": 4000,
        "command": "run_mpnn --gpu {gpu_id}",
        "require_option_d": False,
    })
    # Only cloud:2 and cloud:3 are free -> both forbidden, so nothing launches!
    plan = gfq.plan_assignments(
        cfg,
        qdir,
        _probes(work_busy=True, cloud0_busy=True, cloud1_busy=True),
        _colab_probe(enabled=False),
    )
    assert plan["would_launch"] == []
    by_key = {(s["host"], s["gpu_id"]): s for s in plan["slots"]}
    assert by_key[("cloud", 2)]["status"] == "FORBIDDEN"
    assert by_key[("cloud", 3)]["status"] == "FORBIDDEN"
    assert not any(s.get("colab_tier") in ("T4", "H100") for s in plan["slots"])


def test_cross_project_fair_share(tmp_path: Path) -> None:
    cfg = _cfg()
    qdir = tmp_path / "q"
    dirs = gfq.ensure_queue_dirs(qdir)
    # tgf_beta already holds 1 running GPU; mTGase holds 0
    gfq.atomic_write_json(dirs["running"] / "tgfb_active.json", {
        "job_id": "tgfb_active",
        "project": "tgf_beta",
        "claimed_host": "work",
        "claimed_gpu": 0,
        "claimed_utc": "2026-12-28T01:00:00Z",
    })
    gfq.enqueue_job(qdir, {
        "job_id": "tgfb_next",
        "project": "tgf_beta",
        "job_type": "af2",
        "priority": 10,
        "estimated_vram_mib": 8000,
        "command": "run_tgfb --gpu {gpu_id}",
        "require_option_d": False,
    })
    gfq.enqueue_job(qdir, {
        "job_id": "mtgase_next",
        "project": "mTGase",
        "job_type": "af2",
        "priority": 50,
        "estimated_vram_mib": 8000,
        "command": "run_mtgase --gpu {gpu_id}",
        "require_option_d": False,
    })
    # Only 1 GPU free (cloud:0) -> fair-share must pick mTGase even though tgfb_next has lower priority number!
    plan = gfq.plan_assignments(
        cfg,
        qdir,
        _probes(work_busy=True, cloud1_busy=True),
        _colab_probe(enabled=False),
    )
    assert len(plan["would_launch"]) == 1
    assert plan["would_launch"][0]["job_id"] == "mtgase_next"
    assert plan["would_launch"][0]["project"] == "mTGase"


def test_reconcile_stale_dead_pid_claim(tmp_path: Path) -> None:
    qdir = tmp_path / "q"
    dirs = gfq.ensure_queue_dirs(qdir)
    gfq.atomic_write_json(dirs["running"] / "stale1.json", {
        "job_id": "stale1",
        "project": "tgf_beta",
        "command": "echo hi",
        "claimed_host": "cloud",
        "claimed_gpu": 0,
        "dispatcher_pid": 99999999,
        "status": "running",
    })
    requeued = gfq.reconcile_stale_claims(qdir, _probes(), dry_run=False)
    assert len(requeued) == 1
    assert (dirs["pending"] / "stale1.json").is_file()
    assert not (dirs["running"] / "stale1.json").is_file()
