#!/usr/bin/env python3
"""Unit tests for global zero-setup, cost-aware & co-location GPU fleet queue (it-ops)."""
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


def _colab_probe(
    *,
    enabled: bool = True,
    max_slots: int = 2,
    active_count: int = 0,
    unavailable_tiers: list[str] | None = None,
) -> dict:
    return {
        "enabled": enabled,
        "pool_state": "ACTIVE" if enabled else "STOPPED_BY_PI",
        "max_slots": max_slots,
        "pending_in_colab_queue": 0,
        "running_in_colab_queue": 0,
        "active_slots": [{"slot_name": f"fleet-gpu-{i+1}", "state": "RUNNING"} for i in range(active_count)],
        "forbidden_tiers": ["T4", "H100"],
        "unavailable_tiers": unavailable_tiers or [],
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
    })

    plan1 = gfq.plan_assignments(cfg, qdir, _probes(), _colab_probe())
    assert plan1["would_launch"][0]["device_class"] == "RTX4090_24GB"

    plan2 = gfq.plan_assignments(
        cfg, qdir,
        _probes(cloud0_busy=True, cloud1_busy=True, cloud2_busy=True, cloud2_util=95, cloud3_busy=True, cloud3_util=95),
        _colab_probe(),
    )
    assert plan2["would_launch"][0]["device_class"] == "COLAB_L4"

    plan3 = gfq.plan_assignments(
        cfg, qdir,
        _probes(cloud0_busy=True, cloud1_busy=True, cloud2_busy=True, cloud2_util=95, cloud3_busy=True, cloud3_util=95),
        _colab_probe(enabled=False),
    )
    assert plan3["would_launch"][0]["device_class"] == "A100_80GB"


def test_coexist_90_percent_cap_on_all_devices(tmp_path: Path) -> None:
    cfg = _cfg()
    qdir = tmp_path / "q"
    gfq.enqueue_job(qdir, {
        "job_id": "af3_coex_work",
        "project": "new_proj",
        "job_type": "af3",
        "estimated_vram_mib": 25000,
        "command": "run_af3 --gpu {gpu_id}",
    })

    # work A100 at 88% (<= 90% cap!) with 50 GiB free -> SHARED_OK, co-locates cleanly!
    plan_ok = gfq.plan_assignments(
        cfg, qdir,
        _probes(
            work_busy=True, work_util=88, work_free=50000,
            cloud0_busy=True, cloud0_util=95, cloud1_busy=True, cloud1_util=95,
            cloud2_busy=True, cloud2_util=95, cloud3_busy=True, cloud3_util=95,
        ),
        _colab_probe(enabled=False),
    )
    assert len(plan_ok["would_launch"]) == 1
    assert plan_ok["would_launch"][0]["host"] == "work"
    assert plan_ok["would_launch"][0]["shared_gpu"] is True

    # work A100 at 91% (> 90% cap) -> BUSY, refused!
    plan_busy = gfq.plan_assignments(
        cfg, qdir,
        _probes(
            work_busy=True, work_util=91, work_free=50000,
            cloud0_busy=True, cloud0_util=95, cloud1_busy=True, cloud1_util=95,
            cloud2_busy=True, cloud2_util=95, cloud3_busy=True, cloud3_util=95,
        ),
        _colab_probe(enabled=False),
    )
    assert plan_busy["would_launch"] == []


def test_colab_l4_af3_fallback_fits_and_refused(tmp_path: Path) -> None:
    cfg = _cfg()
    qdir = tmp_path / "q"
    # Small AF3 fits L4 (18,000 + 1,500 margin = 19,500 <= 22,490)
    gfq.enqueue_job(qdir, {
        "job_id": "af3_small_l4",
        "project": "proj_a",
        "job_type": "af3",
        "estimated_vram_mib": 18000,
        "command": "run_af3 --gpu {gpu_id}",
        "colab_spec": {"task_type": "af3_batch"},
    })
    # Large AF3 exceeds L4 with margin (21,500 + 1,500 = 23,000 > 22,490)
    gfq.enqueue_job(qdir, {
        "job_id": "af3_large_no_l4",
        "project": "proj_b",
        "job_type": "af3",
        "estimated_vram_mib": 21500,
        "command": "run_af3 --gpu {gpu_id}",
        "colab_spec": {"task_type": "af3_batch"},
    })

    # All local GPUs saturated (>90%), and Colab G4 & A100 are in HTTP 503 cooldown -> only L4 available!
    plan = gfq.plan_assignments(
        cfg, qdir,
        _probes(
            work_busy=True, work_util=95,
            cloud0_busy=True, cloud0_util=95, cloud1_busy=True, cloud1_util=95,
            cloud2_busy=True, cloud2_util=95, cloud3_busy=True, cloud3_util=95,
        ),
        _colab_probe(unavailable_tiers=["G4", "A100"]),
    )
    assert len(plan["would_launch"]) == 1
    assert plan["would_launch"][0]["job_id"] == "af3_small_l4"
    assert plan["would_launch"][0]["gpu_id"] == "colab:L4"
    assert len(plan["deferred_pending"]) == 1
    assert plan["deferred_pending"][0]["job_id"] == "af3_large_no_l4"
    assert any("VRAM_REFUSED_COLAB" in r for r in plan["deferred_pending"][0]["rejects"])


def test_large_af3_routed_to_a100_or_g4_and_refused_on_4090_or_l4(tmp_path: Path) -> None:
    cfg = _cfg()
    qdir = tmp_path / "q"
    gfq.enqueue_job(qdir, {
        "job_id": "af3_big",
        "project": "proj_a",
        "job_type": "af3",
        "estimated_vram_mib": 32000,
        "command": "run_af3 --gpu {gpu_id}",
        "colab_spec": {"task_type": "af3_batch"},
    })

    plan1 = gfq.plan_assignments(cfg, qdir, _probes(work_busy=True), _colab_probe())
    assert plan1["would_launch"][0]["host"] == "colab"
    assert plan1["would_launch"][0]["device_class"] in ("COLAB_A100", "COLAB_G4")

    plan2 = gfq.plan_assignments(cfg, qdir, _probes(work_busy=True), _colab_probe(enabled=False))
    assert plan2["would_launch"] == []
    assert any("cloud:0: VRAM_REFUSED" in r for r in plan2["deferred_pending"][0]["rejects"])


def test_backfill_vs_wait_for_faster_device(tmp_path: Path) -> None:
    cfg = _cfg()
    qdir = tmp_path / "q"
    gfq.enqueue_job(qdir, {
        "job_id": "af3_med",
        "project": "proj_a",
        "job_type": "af3",
        "estimated_vram_mib": 16000,
        "est_runtime_s": 3000,
        "command": "run_af3 --gpu {gpu_id}",
    })
    plan_backfill = gfq.plan_assignments(cfg, qdir, _probes(work_busy=True, work_util=95), _colab_probe(enabled=False))
    assert plan_backfill["would_launch"][0]["host"] == "cloud"
    assert "BACKFILL_SLOWER_FREE" in plan_backfill["would_launch"][0]["placement_reason"]

    dirs = gfq.ensure_queue_dirs(qdir)
    gfq.atomic_write_json(dirs["running"] / "work_blocker.json", {
        "job_id": "work_blocker",
        "project": "proj_a",
        "claimed_host": "work",
        "claimed_gpu": 0,
        "claimed_utc": "2026-12-28T01:00:00Z",
        "est_runtime_s": 120,
    })
    plan_wait = gfq.plan_assignments(
        cfg,
        qdir,
        _probes(work_busy=True, work_util=95),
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
        "project": "proj_a",
        "job_type": "md",
        "estimated_vram_mib": 6000,
        "command": "run_md --gpu {gpu_id}",
    })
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
        "project": "proj_a",
        "job_type": "af2",
        "estimated_vram_mib": 8000,
        "command": "run_af2 --gpu {gpu_id}",
    })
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
    assert plan["would_launch"][0]["host"] == "cloud"
    assert plan["would_launch"][0]["gpu_id"] == 2
    assert plan["would_launch"][0]["shared_gpu"] is True


def test_colocation_refused_when_vram_insufficient(tmp_path: Path) -> None:
    cfg = _cfg()
    qdir = tmp_path / "q"
    gfq.enqueue_job(qdir, {
        "job_id": "af3_tight_vram",
        "project": "proj_a",
        "job_type": "af3",
        "estimated_vram_mib": 18000,
        "command": "run_af3 --gpu {gpu_id}",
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


def test_no_overlay_defaults_and_cwd_project_autodetect(tmp_path: Path) -> None:
    proj_dir = tmp_path / "protein-design" / "brand_new_target" / "scripts"
    proj_dir.mkdir(parents=True)
    assert gfq.detect_project_from_cwd(proj_dir) == "brand_new_target"

    cfg = gfq.load_merged_config(CONFIG_PATH)
    assert cfg.get("hosts", {}).get("work", {}).get("coexist_max_util_pct") == 90
    assert cfg.get("hosts", {}).get("cloud", {}).get("coexist_max_util_pct") == 90

    qdir = tmp_path / "q"
    p = gfq.enqueue_job(qdir, {
        "job_id": "zero_setup_job",
        "project": "auto",
        "job_type": "md",
        "estimated_vram_mib": 5000,
        "command": "echo ok {gpu_id}",
    })
    rec = gfq.load_json_dict(p)
    assert rec["require_option_d"] is False


def test_cross_project_fair_share(tmp_path: Path) -> None:
    cfg = _cfg()
    qdir = tmp_path / "q"
    dirs = gfq.ensure_queue_dirs(qdir)
    gfq.atomic_write_json(dirs["running"] / "projA_active.json", {
        "job_id": "projA_active",
        "project": "proj_a",
        "claimed_host": "work",
        "claimed_gpu": 0,
        "claimed_utc": "2026-12-28T01:00:00Z",
    })
    gfq.enqueue_job(qdir, {
        "job_id": "projA_next",
        "project": "proj_a",
        "job_type": "af2",
        "priority": 10,
        "estimated_vram_mib": 8000,
        "command": "run_a --gpu {gpu_id}",
    })
    gfq.enqueue_job(qdir, {
        "job_id": "projB_next",
        "project": "proj_b",
        "job_type": "af2",
        "priority": 50,
        "estimated_vram_mib": 8000,
        "command": "run_b --gpu {gpu_id}",
    })
    plan = gfq.plan_assignments(
        cfg,
        qdir,
        _probes(work_busy=True, cloud0_busy=False, cloud1_busy=True, cloud2_busy=True, cloud2_util=95, cloud3_busy=True, cloud3_util=95),
        _colab_probe(enabled=False),
    )
    assert len(plan["would_launch"]) == 1
    assert plan["would_launch"][0]["job_id"] == "projB_next"
    assert plan["would_launch"][0]["project"] == "proj_b"
