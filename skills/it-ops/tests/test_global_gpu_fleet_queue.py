#!/usr/bin/env python3
"""Unit tests for global cost-aware & co-location GPU fleet queue dispatcher (it-ops)."""
from __future__ import annotations

import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
CONFIG_PATH = Path(__file__).resolve().parents[1] / "config" / "fleet_config.json"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import gpu_fleet_queue as gfq  # noqa: E402


def _cfg() -> dict:
    return gfq.load_json_dict(CONFIG_PATH)


def _probes(
    *,
    work_busy: bool = False,
    work_util: int = 100,
    work_free: int = 46920,
    cloud0_busy: bool = False,
    cloud0_util: int = 100,
    cloud0_free: int = 14564,
    cloud1_busy: bool = False,
    cloud1_util: int = 100,
    cloud1_free: int = 16564,
    cloud2_busy: bool = False,
    cloud2_util: int = 64,
    cloud2_free: int = 23209,
    cloud3_busy: bool = False,
    cloud3_util: int = 94,
    cloud3_free: int = 21330,
) -> dict[str, dict]:
    return {
        "work": {
            "host": "work",
            "error": None,
            "gpus": {
                0: {
                    "index": 0,
                    "util_pct": work_util if work_busy else 0,
                    "mem_used_mib": (81920 - work_free) if work_busy else 10,
                    "mem_free_mib": work_free if work_busy else 81910,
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
                    "util_pct": cloud0_util if cloud0_busy else 0,
                    "mem_used_mib": (24564 - cloud0_free) if cloud0_busy else 4,
                    "mem_free_mib": cloud0_free if cloud0_busy else 24560,
                    "mem_total_mib": 24564,
                    "pids": [2001] if cloud0_busy else [],
                    "pids_count": 1 if cloud0_busy else 0,
                },
                1: {
                    "index": 1,
                    "util_pct": cloud1_util if cloud1_busy else 0,
                    "mem_used_mib": (24564 - cloud1_free) if cloud1_busy else 4,
                    "mem_free_mib": cloud1_free if cloud1_busy else 24560,
                    "mem_total_mib": 24564,
                    "pids": [2002] if cloud1_busy else [],
                    "pids_count": 1 if cloud1_busy else 0,
                },
                2: {
                    "index": 2,
                    "util_pct": cloud2_util if cloud2_busy else 0,
                    "mem_used_mib": (24564 - cloud2_free) if cloud2_busy else 4,
                    "mem_free_mib": cloud2_free if cloud2_busy else 24560,
                    "mem_total_mib": 24564,
                    "pids": [2003] if cloud2_busy else [],
                    "pids_count": 1 if cloud2_busy else 0,
                },
                3: {
                    "index": 3,
                    "util_pct": cloud3_util if cloud3_busy else 0,
                    "mem_used_mib": (24564 - cloud3_free) if cloud3_busy else 4,
                    "mem_free_mib": cloud3_free if cloud3_busy else 24560,
                    "mem_total_mib": 24564,
                    "pids": [2004] if cloud3_busy else [],
                    "pids_count": 1 if cloud3_busy else 0,
                },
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

    # When all 4 cloud 4090s are saturated: Colab L4 beats work A100 for MD!
    plan2 = gfq.plan_assignments(
        cfg, qdir,
        _probes(cloud0_busy=True, cloud1_busy=True, cloud2_busy=True, cloud2_util=95, cloud3_busy=True, cloud3_util=95),
        _colab_probe(),
    )
    assert plan2["would_launch"][0]["device_class"] == "COLAB_L4"

    # When all 4090s are saturated and Colab is disabled: backfills onto idle work A100
    plan3 = gfq.plan_assignments(
        cfg, qdir,
        _probes(cloud0_busy=True, cloud1_busy=True, cloud2_busy=True, cloud2_util=95, cloud3_busy=True, cloud3_util=95),
        _colab_probe(enabled=False),
    )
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

    # work A100 saturated, cloud 4090s free (24.5 GB < 32 GB), Colab free -> MUST go to Colab A100/G4, NEVER 4090!
    plan1 = gfq.plan_assignments(cfg, qdir, _probes(work_busy=True), _colab_probe())
    assert plan1["would_launch"][0]["host"] == "colab"
    assert plan1["would_launch"][0]["device_class"] in ("COLAB_A100", "COLAB_G4")

    # With work A100 busy and Colab disabled -> cloud 4090s must refuse due to VRAM!
    plan2 = gfq.plan_assignments(cfg, qdir, _probes(work_busy=True), _colab_probe(enabled=False))
    assert plan2["would_launch"] == []
    assert plan2["deferred_pending"][0]["reason"] == "ALL_FITTING_BUSY"
    assert any("cloud:0: VRAM_REFUSED" in r for r in plan2["deferred_pending"][0]["rejects"])


def test_backfill_vs_wait_for_faster_device(tmp_path: Path) -> None:
    cfg = _cfg()
    qdir = tmp_path / "q"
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


def test_idle_preferred_before_shared_and_all_4_cloud_gpus_authorized(tmp_path: Path) -> None:
    cfg = _cfg()
    qdir = tmp_path / "q"
    gfq.enqueue_job(qdir, {
        "job_id": "md_idle_first",
        "project": "tgf_beta",
        "job_type": "md",
        "estimated_vram_mib": 6000,
        "command": "run_md --gpu {gpu_id}",
        "require_option_d": False,
    })
    # GPU 2 is partially busy (64% util), GPU 3 is completely idle -> MUST pick idle GPU 3 first!
    plan = gfq.plan_assignments(
        cfg,
        qdir,
        _probes(work_busy=True, cloud0_busy=True, cloud1_busy=True, cloud2_busy=True, cloud2_util=64, cloud3_busy=False),
        _colab_probe(enabled=False),
    )
    assert len(plan["would_launch"]) == 1
    assert plan["would_launch"][0]["host"] == "cloud"
    assert plan["would_launch"][0]["gpu_id"] == 3
    assert plan["would_launch"][0]["shared_gpu"] is False


def test_colocation_fits_picks_most_spare_vram_and_compute(tmp_path: Path) -> None:
    cfg = _cfg()
    qdir = tmp_path / "q"
    gfq.enqueue_job(qdir, {
        "job_id": "af2_colocate",
        "project": "tgf_beta",
        "job_type": "af2",
        "estimated_vram_mib": 8000,
        "command": "run_af2 --gpu {gpu_id}",
        "require_option_d": False,
    })
    # No idle GPUs anywhere. cloud:0 is 100% saturated, cloud:1 is 70% with 16 GiB free,
    # cloud:2 is 64% with 23.2 GiB free, cloud:3 is 94% saturated -> MUST co-locate on cloud:2!
    plan = gfq.plan_assignments(
        cfg,
        qdir,
        _probes(
            work_busy=True, work_util=100,
            cloud0_busy=True, cloud0_util=100, cloud0_free=7784,
            cloud1_busy=True, cloud1_util=70, cloud1_free=16000,
            cloud2_busy=True, cloud2_util=64, cloud2_free=23209,
            cloud3_busy=True, cloud3_util=94, cloud3_free=21330,
        ),
        _colab_probe(enabled=False),
    )
    assert len(plan["would_launch"]) == 1
    launch = plan["would_launch"][0]
    assert launch["host"] == "cloud"
    assert launch["gpu_id"] == 2
    assert launch["shared_gpu"] is True
    assert "COLOCATE_SHARED_GPU" in launch["placement_reason"]


def test_colocation_refused_when_vram_insufficient(tmp_path: Path) -> None:
    cfg = _cfg()
    qdir = tmp_path / "q"
    # Requires 18000 MiB + 1500 MiB safety margin = 19500 MiB; cloud:2 only has 15000 MiB free!
    gfq.enqueue_job(qdir, {
        "job_id": "af3_tight_vram",
        "project": "tgf_beta",
        "job_type": "af3",
        "estimated_vram_mib": 18000,
        "command": "run_af3 --gpu {gpu_id}",
        "require_option_d": False,
    })
    plan = gfq.plan_assignments(
        cfg,
        qdir,
        _probes(
            work_busy=True, work_util=100,
            cloud0_busy=True, cloud0_util=100, cloud0_free=7784,
            cloud1_busy=True, cloud1_util=100, cloud1_free=15000,
            cloud2_busy=True, cloud2_util=60, cloud2_free=15000,
            cloud3_busy=True, cloud3_util=94, cloud3_free=15000,
        ),
        _colab_probe(enabled=False),
    )
    assert plan["would_launch"] == []
    assert any("VRAM_REFUSED_COEXIST" in r for r in plan["deferred_pending"][0]["rejects"])


def test_cross_project_fair_share(tmp_path: Path) -> None:
    cfg = _cfg()
    qdir = tmp_path / "q"
    dirs = gfq.ensure_queue_dirs(qdir)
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
    plan = gfq.plan_assignments(
        cfg,
        qdir,
        _probes(work_busy=True, cloud0_busy=False, cloud1_busy=True, cloud2_busy=True, cloud2_util=95, cloud3_busy=True, cloud3_util=95),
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
        "claimed_gpu": 2,
        "dispatcher_pid": 99999999,
        "status": "running",
    })
    requeued = gfq.reconcile_stale_claims(qdir, _probes(), dry_run=False)
    assert len(requeued) == 1
    assert (dirs["pending"] / "stale1.json").is_file()
    assert not (dirs["running"] / "stale1.json").is_file()
