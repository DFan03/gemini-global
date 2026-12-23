#!/usr/bin/env python3
"""Merge an AF3 PyMOL session (.pse) and an MD PyMOL session (.pse) safely.

PyMOL 2.5.0 segfault-safe design:
  - Uses pure-Python ``cmd.get_session()`` / ``cmd.set_session()`` merging with
    ``unique_id`` offset instead of ``cmd.load(..., partial=1)``.
  - Strictly two disjoint top-level groups: ``--af3-group`` (default ``AF3``)
    and ``--md-group`` (default ``MD``), with 0 stray ungrouped objects/selections.
  - Renames measurement objects to ``af3_*`` and ``md_*`` to prevent collisions.
  - Rigidly Kabsch-aligns ALL states of every MD molecule via
    ``cmd.transform_object(obj, mat16, state=0, homogenous=1)`` onto ``--ref-obj``
    (auto-detected: ``holo_best_model`` -> ``holo_best`` molecule -> first AF3
    molecule) using ``--ref-chain`` CA atoms.
  - Optional (default-on) fail-closed reload verification asserting group purity,
    disjoint members, state integrity, and Catcher/reference CA RMSD bounds.

Run on a compute node with PyMOL installed (never on login nodes):
  /path/to/pymol/bin/python build_combined_af3_md_pse.py \
    --af3-pse path/to/all_af3.pse \
    --md-pse path/to/all_md.pse \
    --out-pse path/to/combined.pse \
    --verify-reload
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import time
from typing import Any, Sequence

import numpy as np


def _kabsch_rigid(P: np.ndarray, Q: np.ndarray) -> tuple[np.ndarray, float]:
    """Compute exact 4x4 row-major rigid transform T mapping P -> Q."""
    if P.shape != Q.shape or P.shape[0] < 3 or P.shape[1] != 3:
        raise ValueError(f"Invalid Kabsch shapes: P={P.shape}, Q={Q.shape}")
    p_c = P.mean(axis=0)
    q_c = Q.mean(axis=0)
    Pc = P - p_c
    Qc = Q - q_c
    C = Pc.T @ Qc
    V, _, Wt = np.linalg.svd(C)
    det = np.linalg.det(V @ Wt)
    D = np.diag([1.0, 1.0, 1.0 if det >= 0.0 else -1.0])
    R = Wt.T @ D @ V.T
    t = q_c - R @ p_c
    T = np.eye(4, dtype=np.float64)
    T[:3, :3] = R
    T[:3, 3] = t
    P_fit = (R @ P.T).T + t
    rmsd = float(np.sqrt(np.mean(np.sum((P_fit - Q) ** 2, axis=1))))
    return T, rmsd


def _direct_rmsd(P: np.ndarray, Q: np.ndarray) -> float:
    return float(np.sqrt(np.mean(np.sum((P - Q) ** 2, axis=1))))


def _get_ca_map(cmd, obj: str, chain: str = "A", state: int = 1) -> dict[int, np.ndarray]:
    """Return {resv: xyz} for chain CA atoms of `obj` at `state`."""
    sel = f"{obj} and chain {chain} and name CA"
    resvs: list[int] = []
    cmd.iterate(sel, "resvs.append(resv)", space={"resvs": resvs})
    coords = cmd.get_coords(sel, state=state)
    if coords is None or len(coords) == 0:
        raise RuntimeError(f"No chain {chain} CA coordinates in {obj} state={state}")
    if len(resvs) != len(coords):
        raise RuntimeError(
            f"resv/coord mismatch in {obj} state={state}: {len(resvs)} vs {len(coords)}"
        )
    return {int(rv): np.asarray(xyz, dtype=np.float64) for rv, xyz in zip(resvs, coords)}


def _common_ca_arrays(
    cmd,
    ref_obj: str,
    mob_obj: str,
    *,
    ref_chain: str = "A",
    mob_state: int = 1,
    ref_state: int = 1,
    min_common_ca: int = 20,
) -> tuple[np.ndarray, np.ndarray, int]:
    ref_map = _get_ca_map(cmd, ref_obj, chain=ref_chain, state=ref_state)
    mob_map = _get_ca_map(cmd, mob_obj, chain=ref_chain, state=mob_state)
    common = sorted(set(ref_map.keys()) & set(mob_map.keys()))
    if len(common) < min_common_ca:
        raise RuntimeError(
            f"Too few common chain {ref_chain} CA residues between {ref_obj} and {mob_obj}: {len(common)}"
        )
    P = np.stack([mob_map[r] for r in common], axis=0)
    Q = np.stack([ref_map[r] for r in common], axis=0)
    return P, Q, len(common)


def _auto_detect_ref_obj(cmd, requested: str | None) -> str:
    all_names = cmd.get_names("all")
    mol_names = [n for n in all_names if cmd.get_type(n) == "object:molecule"]
    if requested:
        if requested not in mol_names:
            raise RuntimeError(f"Requested --ref-obj {requested!r} not found among AF3 molecules: {mol_names}")
        return requested
    for preferred in ("holo_best_model", "holo_best"):
        if preferred in mol_names:
            return preferred
    if not mol_names:
        raise RuntimeError("No object:molecule found in AF3 session.")
    return mol_names[0]


def _extract_group_tree(cmd) -> dict[str, list[str]]:
    """Return {group_name: [direct_child_names]} from PyMOL session metadata."""
    sess = cmd.get_session()
    all_names = set(cmd.get_names("all"))
    all_groups = {n for n in all_names if cmd.get_type(n) == "object:group"}
    by_parent: dict[str, list[str]] = {g: [] for g in all_groups}
    for e in sess.get("names") or []:
        if not e:
            continue
        name = e[0]
        if name not in all_names:
            continue
        if len(e) >= 7 and isinstance(e[6], str) and e[6] in all_groups:
            by_parent[e[6]].append(name)
    return by_parent


def _extract_top_level(cmd) -> tuple[list[str], list[str]]:
    """Return (top_level_groups, top_level_nongroup_objects_and_selections)."""
    all_names = cmd.get_names("all")
    all_set = set(all_names)
    groups = {n for n in all_names if cmd.get_type(n) == "object:group"}
    parent_of: dict[str, str] = {}
    sess = cmd.get_session()
    for e in sess.get("names") or []:
        if not e:
            continue
        name = e[0]
        if name not in all_set:
            continue
        if len(e) >= 7 and isinstance(e[6], str) and e[6] in groups:
            parent_of[name] = e[6]
    top_groups = [n for n in all_names if n in groups and n not in parent_of]
    top_other = [n for n in all_names if n not in groups and n not in parent_of]
    return top_groups, top_other


def _group_members_recursive(tree: dict[str, list[str]], root: str) -> list[str]:
    out: list[str] = []
    seen = set()
    stack = list(tree.get(root, []))
    while stack:
        x = stack.pop(0)
        if x in seen:
            continue
        seen.add(x)
        if x in tree:
            stack.extend(tree[x])
        else:
            out.append(x)
    return out


def _delete_selections(cmd) -> list[str]:
    removed = []
    for n in list(cmd.get_names("all")):
        if cmd.get_type(n) == "selection":
            cmd.delete(n)
            removed.append(n)
    return removed


def _merge_colors(
    base_colors: list[Any],
    extra_colors: list[Any],
) -> tuple[list[Any], dict[int, int]]:
    """Merge PyMOL custom color lists by name; return (merged, extra_idx_map)."""
    merged = list(base_colors or [])
    by_name: dict[str, int] = {}
    max_idx = 5387
    for c in merged:
        if c and len(c) >= 2:
            by_name[c[0]] = int(c[1])
            max_idx = max(max_idx, int(c[1]))
    remap: dict[int, int] = {}
    for c in extra_colors or []:
        if not c or len(c) < 2:
            continue
        name, idx = c[0], int(c[1])
        if name in by_name:
            remap[idx] = by_name[name]
        else:
            max_idx += 1
            c_new = list(c)
            c_new[1] = max_idx
            merged.append(c_new)
            by_name[name] = max_idx
            remap[idx] = max_idx
    return merged, remap


def _merge_unique_settings(
    base_us: list[Any],
    extra_us: list[Any],
) -> tuple[list[Any], int]:
    """Merge PyMOL unique_settings lists; return (merged, n_collisions)."""
    out = list(base_us or [])
    seen = {int(item[0]) for item in out if item and len(item) >= 2}
    n_coll = 0
    for item in extra_us or []:
        if not item or len(item) < 2:
            continue
        uid = int(item[0])
        if uid in seen:
            n_coll += 1
            continue
        out.append(item)
        seen.add(uid)
    return out, n_coll


def _max_atom_unique_id(sess: dict[str, Any]) -> int:
    """Return max atom unique_id present in a PyMOL session's names table."""
    max_uid = 0
    for entry in sess.get("names") or []:
        if not entry or len(entry) < 6:
            continue
        if int(entry[4]) != 1:  # ObjectMolecule type code in PyMOL 2.5.0
            continue
        obj = entry[5]
        if not isinstance(obj, (list, tuple)) or len(obj) < 8:
            continue
        atoms = obj[7]
        if not isinstance(atoms, (list, tuple)):
            continue
        for at in atoms:
            if isinstance(at, (list, tuple)) and len(at) >= 34 and isinstance(at[33], int):
                if at[33] > max_uid:
                    max_uid = at[33]
    return max_uid


def _offset_unique_ids_in_session(sess: dict[str, Any], offset: int) -> tuple[int, int]:
    """Shift atom unique_ids and unique_settings keys in a session dict by `offset`."""
    if offset <= 0:
        return 0, 0
    n_atoms = 0
    for entry in sess.get("names") or []:
        if not entry or len(entry) < 6:
            continue
        if int(entry[4]) != 1:
            continue
        obj = entry[5]
        if not isinstance(obj, (list, tuple)) or len(obj) < 8:
            continue
        atoms = obj[7]
        if not isinstance(atoms, (list, tuple)):
            continue
        for at in atoms:
            if isinstance(at, list) and len(at) >= 34 and isinstance(at[33], int) and at[33] > 0:
                at[33] += offset
                n_atoms += 1
    n_us = 0
    new_us = []
    for item in sess.get("unique_settings") or []:
        if isinstance(item, list) and len(item) >= 2 and isinstance(item[0], int) and item[0] > 0:
            new_us.append([item[0] + offset, item[1]])
            n_us += 1
        else:
            new_us.append(item)
    sess["unique_settings"] = new_us
    return n_atoms, n_us


def _assign_orphan_md_meas_parent(
    existing_parent: str | None,
    md_subgroups: list[str],
    preferred_default: str | None,
) -> str | None:
    md_set = set(md_subgroups)
    if existing_parent and existing_parent in md_set:
        return existing_parent
    if preferred_default and preferred_default in md_set:
        return preferred_default
    return md_subgroups[0] if md_subgroups else None


def verify_combined_pse(
    pse_path: Path,
    *,
    ref_obj: str,
    ref_chain: str = "A",
    af3_group: str = "AF3",
    md_group: str = "MD",
    primary_md_obj: str | None = None,
    max_s1_rmsd: float = 3.5,
    max_last_rmsd: float = 5.0,
    min_common_ca: int = 20,
) -> dict[str, Any]:
    """Fresh headless PyMOL reload & fail-closed assertion suite."""
    from pymol import cmd

    pse_path = Path(pse_path)
    if not pse_path.is_file():
        raise FileNotFoundError(f"Missing combined pse: {pse_path}")

    cmd.reinitialize()
    cmd.load(str(pse_path))

    all_names = cmd.get_names("all")
    enabled_names = set(cmd.get_names("all", enabled_only=1))
    top_groups, top_other = _extract_top_level(cmd)
    tree = _extract_group_tree(cmd)

    af3_members = _group_members_recursive(tree, af3_group)
    md_members = _group_members_recursive(tree, md_group)
    overlap = sorted(set(af3_members) & set(md_members))

    errors: list[str] = []
    expected_top = sorted([af3_group, md_group])
    if sorted(top_groups) != expected_top:
        errors.append(f"top_level_groups={top_groups} != {expected_top}")
    if top_other:
        errors.append(f"stray ungrouped objects/selections={top_other}")
    if not af3_members:
        errors.append(f"{af3_group} has 0 leaf members")
    if not md_members:
        errors.append(f"{md_group} has 0 leaf members")
    if overlap:
        errors.append(f"{af3_group}/{md_group} overlap: {overlap}")

    md_mol_checks: dict[str, dict[str, Any]] = {}
    for m in sorted(md_members):
        if cmd.get_type(m) != "object:molecule":
            continue
        ns = int(cmd.count_states(m))
        chains = sorted(cmd.get_chains(m))
        md_mol_checks[m] = {"states": ns, "chains": chains}
        if ns < 1:
            errors.append(f"{m} has {ns} states")

    # Select primary MD molecule for RMSD check
    align_check_obj = primary_md_obj
    if not align_check_obj or align_check_obj not in md_mol_checks:
        if "b1_rep1" in md_mol_checks:
            align_check_obj = "b1_rep1"
        elif md_mol_checks:
            align_check_obj = sorted(md_mol_checks.keys())[0]
        else:
            align_check_obj = None

    s1_rmsd = None
    last_rmsd = None
    last_state = None
    primary_states = 0
    if ref_obj not in all_names:
        errors.append(f"missing ref_obj {ref_obj}")
    elif not align_check_obj:
        errors.append(f"no MD molecule found inside {md_group}")
    else:
        primary_states = int(cmd.count_states(align_check_obj))
        P1, Q1, _ = _common_ca_arrays(
            cmd, ref_obj, align_check_obj, ref_chain=ref_chain, mob_state=1, ref_state=1, min_common_ca=min_common_ca
        )
        s1_rmsd = _direct_rmsd(P1, Q1)
        if s1_rmsd >= max_s1_rmsd:
            errors.append(f"{align_check_obj} s1 chain {ref_chain} CA RMSD={s1_rmsd:.3f} >= {max_s1_rmsd:.3f} A")
        last_state = min(50, primary_states)
        Pn, Qn, _ = _common_ca_arrays(
            cmd, ref_obj, align_check_obj, ref_chain=ref_chain, mob_state=last_state, ref_state=1, min_common_ca=min_common_ca
        )
        last_rmsd = _direct_rmsd(Pn, Qn)
        if last_rmsd >= max_last_rmsd:
            errors.append(
                f"{align_check_obj} s{last_state} chain {ref_chain} CA RMSD={last_rmsd:.3f} >= {max_last_rmsd:.3f} A"
            )

    if af3_group not in enabled_names:
        errors.append(f"{af3_group} not enabled on open")
    if md_group in enabled_names:
        errors.append(f"{md_group} should be disabled on open")

    af3_meas = sorted(m for m in af3_members if cmd.get_type(m) == "object:measurement")
    md_meas = sorted(m for m in md_members if cmd.get_type(m) == "object:measurement")

    return {
        "out_name": pse_path.name,
        "path": str(pse_path),
        "bytes": pse_path.stat().st_size,
        "passed": len(errors) == 0,
        "errors": errors,
        "ref_obj": ref_obj,
        "ref_chain": ref_chain,
        "primary_md_obj": align_check_obj,
        "top_level_groups": top_groups,
        "top_level_other": top_other,
        "af3_subgroups": tree.get(af3_group, []),
        "md_subgroups": tree.get(md_group, []),
        "n_af3_members": len(af3_members),
        "n_md_members": len(md_members),
        "af3_meas": af3_meas,
        "md_meas": md_meas,
        "primary_md_states": primary_states,
        "primary_md_s1_rmsd": round(s1_rmsd, 4) if s1_rmsd is not None else None,
        "primary_md_last_state": last_state,
        "primary_md_last_rmsd": round(last_rmsd, 4) if last_rmsd is not None else None,
        "md_mol_checks": md_mol_checks,
        "enabled_names": sorted(enabled_names),
    }


def build_combined_pse(
    *,
    af3_pse: Path,
    md_pse: Path,
    out_pse: Path,
    ref_obj: str | None = None,
    ref_chain: str = "A",
    af3_group: str = "AF3",
    md_group: str = "MD",
    af3_enabled_subgroup: str | None = "holo_best",
    md_enabled_subgroup: str | None = "b1_holo_neut",
    max_s1_rmsd: float = 3.5,
    max_last_rmsd: float = 5.0,
    min_common_ca: int = 20,
    verify_reload: bool = True,
) -> dict[str, Any]:
    """Merge af3_pse + md_pse atomically into out_pse with rigid Kabsch all-state alignment."""
    from pymol import cmd

    t0 = time.time()
    af3_pse = Path(af3_pse)
    md_pse = Path(md_pse)
    out_pse = Path(out_pse)
    if not af3_pse.is_file():
        raise FileNotFoundError(f"Missing AF3 pse: {af3_pse}")
    if not md_pse.is_file():
        raise FileNotFoundError(f"Missing MD pse: {md_pse}")

    # 1. Load, clean, rename measurements, group, and capture AF3 session
    cmd.reinitialize()
    cmd.load(str(af3_pse))
    af3_removed_sels = _delete_selections(cmd)
    af3_tree_orig = _extract_group_tree(cmd)
    af3_parent_orig: dict[str, str] = {}
    for g, children in af3_tree_orig.items():
        for ch in children:
            af3_parent_orig[ch] = g

    af3_subgroups = [n for n in cmd.get_names("all") if cmd.get_type(n) == "object:group"]
    af3_renames: dict[str, str] = {}
    for n in list(cmd.get_names("all")):
        if cmd.get_type(n) == "object:measurement" and not n.startswith("af3_"):
            new_n = f"af3_{n}"
            cmd.set_name(n, new_n)
            af3_renames[n] = new_n
            if n in af3_parent_orig:
                af3_parent_orig[new_n] = af3_parent_orig.pop(n)

    resolved_ref = _auto_detect_ref_obj(cmd, ref_obj)
    ref_ca_map = _get_ca_map(cmd, resolved_ref, chain=ref_chain, state=1)

    af3_all_names = set(cmd.get_names("all"))
    af3_subgroup_set = set(af3_subgroups)
    for obj, parent in af3_parent_orig.items():
        if obj in cmd.get_names("all") and parent in af3_subgroup_set:
            cmd.group(parent, obj, action="add")

    af3_top_items = list(af3_subgroups)
    post_af3_tree = _extract_group_tree(cmd)
    af3_grouped_children = {c for g in af3_subgroup_set for c in post_af3_tree.get(g, [])}
    default_af3_sub = (
        af3_enabled_subgroup
        if af3_enabled_subgroup in af3_subgroup_set
        else (af3_subgroups[0] if af3_subgroups else None)
    )
    for n in sorted(af3_all_names):
        if n not in af3_subgroup_set and n not in af3_grouped_children and n in cmd.get_names("all"):
            if cmd.get_type(n) == "selection":
                continue
            if n.startswith("af3_") and default_af3_sub:
                cmd.group(default_af3_sub, n, action="add")
            else:
                af3_top_items.append(n)

    cmd.group(af3_group, " ".join(af3_top_items), action="add")
    for g in af3_subgroups:
        if default_af3_sub and g == default_af3_sub:
            cmd.enable(g)
        else:
            cmd.disable(g)
    cmd.enable(af3_group)
    s_af3 = cmd.get_session()

    # 2. Load, clean, rename measurements, rigidly align ALL MD states, group, capture MD session
    cmd.reinitialize()
    cmd.load(str(md_pse))
    md_removed_sels = _delete_selections(cmd)
    md_tree_orig = _extract_group_tree(cmd)
    md_parent_orig: dict[str, str] = {}
    for g, children in md_tree_orig.items():
        for ch in children:
            md_parent_orig[ch] = g

    md_subgroups = [n for n in cmd.get_names("all") if cmd.get_type(n) == "object:group"]
    md_renames: dict[str, str] = {}
    for n in sorted(list(cmd.get_names("all"))):
        if n in cmd.get_names("all") and cmd.get_type(n) == "object:measurement" and not n.startswith("md_"):
            new_n = f"md_{n}"
            cmd.set_name(n, new_n)
            md_renames[n] = new_n
            if n in md_parent_orig:
                md_parent_orig[new_n] = md_parent_orig.pop(n)

    md_all_names = set(cmd.get_names("all"))
    md_mol_objs = sorted(n for n in md_all_names if cmd.get_type(n) == "object:molecule")
    if not md_mol_objs:
        raise RuntimeError(f"No object:molecule found in MD pse: {md_pse}")

    align_stats: dict[str, dict[str, Any]] = {}
    for mob in md_mol_objs:
        ns = int(cmd.count_states(mob))
        mob_map_1 = _get_ca_map(cmd, mob, chain=ref_chain, state=1)
        mob_map_n = _get_ca_map(cmd, mob, chain=ref_chain, state=ns)
        common = sorted(set(ref_ca_map.keys()) & set(mob_map_1.keys()) & set(mob_map_n.keys()))
        if len(common) < min_common_ca:
            raise RuntimeError(
                f"Too few common chain {ref_chain} CA residues between {resolved_ref} and {mob}: {len(common)}"
            )
        P1 = np.stack([mob_map_1[r] for r in common], axis=0)
        Pn = np.stack([mob_map_n[r] for r in common], axis=0)
        Q = np.stack([ref_ca_map[r] for r in common], axis=0)

        raw_s1 = _direct_rmsd(P1, Q)
        internal_disp_before = float(np.linalg.norm(P1[0] - Pn[0]))
        T, kabsch_s1 = _kabsch_rigid(P1, Q)
        cmd.transform_object(mob, T.reshape(16).tolist(), state=0, homogenous=1)

        mob_after_1 = _get_ca_map(cmd, mob, chain=ref_chain, state=1)
        mob_after_n = _get_ca_map(cmd, mob, chain=ref_chain, state=ns)
        P1_after = np.stack([mob_after_1[r] for r in common], axis=0)
        Pn_after = np.stack([mob_after_n[r] for r in common], axis=0)
        after_s1 = _direct_rmsd(P1_after, Q)
        after_sn = _direct_rmsd(Pn_after, Q)
        internal_disp_after = float(np.linalg.norm(P1_after[0] - Pn_after[0]))

        align_stats[mob] = {
            "states": ns,
            "n_common_ca": len(common),
            "raw_s1_rmsd": round(raw_s1, 4),
            "kabsch_s1_rmsd": round(kabsch_s1, 4),
            "after_s1_rmsd": round(after_s1, 4),
            "after_last_rmsd": round(after_sn, 4),
            "internal_disp_delta": round(abs(internal_disp_after - internal_disp_before), 6),
        }

    md_subgroup_set = set(md_subgroups)
    for obj, parent in md_parent_orig.items():
        if obj in cmd.get_names("all") and parent in md_subgroup_set:
            cmd.group(parent, obj, action="add")

    md_top_items = list(md_subgroups)
    post_md_tree = _extract_group_tree(cmd)
    md_grouped_children = {c for g in md_subgroup_set for c in post_md_tree.get(g, [])}
    default_md_sub = (
        md_enabled_subgroup
        if md_enabled_subgroup in md_subgroup_set
        else (md_subgroups[0] if md_subgroups else None)
    )
    for n in sorted(md_all_names):
        if n not in md_subgroup_set and n not in md_grouped_children and n in cmd.get_names("all"):
            if cmd.get_type(n) == "object:measurement":
                target_g = _assign_orphan_md_meas_parent(md_parent_orig.get(n), md_subgroups, default_md_sub)
                if target_g:
                    cmd.group(target_g, n, action="add")
                else:
                    md_top_items.append(n)
            elif cmd.get_type(n) != "selection":
                md_top_items.append(n)

    cmd.group(md_group, " ".join(md_top_items), action="add")
    for g in md_subgroups:
        if default_md_sub and g == default_md_sub:
            cmd.enable(g)
        else:
            cmd.disable(g)
    cmd.disable(md_group)
    s_md = cmd.get_session()

    # 3. Pure-Python session merge with unique_id offset (0 segfaults, 0 collisions)
    af3_entries = [x for x in (s_af3.get("names") or []) if x is not None]
    md_entries = [x for x in (s_md.get("names") or []) if x is not None]
    name_overlap = sorted({x[0] for x in af3_entries} & {x[0] for x in md_entries})
    if name_overlap:
        raise RuntimeError(f"AF3/MD object name overlap: {name_overlap}")

    merged_colors, _ = _merge_colors(s_af3.get("colors", []), s_md.get("colors", []))
    af3_max_uid = _max_atom_unique_id(s_af3)
    md_us_offset = af3_max_uid + 1000 if af3_max_uid > 0 else 0
    _offset_unique_ids_in_session(s_md, md_us_offset)
    merged_us, us_collisions = _merge_unique_settings(
        s_af3.get("unique_settings", []), s_md.get("unique_settings", [])
    )

    merged_sess = dict(s_af3)
    merged_sess["names"] = [None] + af3_entries + md_entries
    merged_sess["colors"] = merged_colors
    merged_sess["unique_settings"] = merged_us

    # 4. Load merged session, frame on ref_obj, save atomically
    cmd.reinitialize()
    cmd.set_session(merged_sess, partial=0, quiet=1)
    cmd.frame(1)
    cmd.orient(resolved_ref)
    cmd.zoom(resolved_ref, 4)

    out_pse.parent.mkdir(parents=True, exist_ok=True)
    tmp_pse = out_pse.parent / f".tmp_{os.getpid()}_{out_pse.name}"
    try:
        cmd.save(str(tmp_pse), format="pse")
        os.replace(str(tmp_pse), str(out_pse))
    finally:
        if tmp_pse.exists():
            tmp_pse.unlink()

    elapsed = round(time.time() - t0, 2)
    if verify_reload:
        result = verify_combined_pse(
            out_pse,
            ref_obj=resolved_ref,
            ref_chain=ref_chain,
            af3_group=af3_group,
            md_group=md_group,
            max_s1_rmsd=max_s1_rmsd,
            max_last_rmsd=max_last_rmsd,
            min_common_ca=min_common_ca,
        )
    else:
        result = {
            "out_name": out_pse.name,
            "path": str(out_pse),
            "bytes": out_pse.stat().st_size,
            "passed": True,
            "errors": [],
            "ref_obj": resolved_ref,
            "ref_chain": ref_chain,
        }

    result["build_elapsed_s"] = elapsed
    result["af3_removed_sels"] = af3_removed_sels
    result["md_removed_sels"] = md_removed_sels
    result["af3_renames"] = af3_renames
    result["md_renames"] = md_renames
    result["align_stats"] = align_stats
    result["unique_settings_collisions"] = us_collisions
    result["md_unique_id_offset"] = md_us_offset
    return result


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--af3-pse", type=Path, required=True, help="Input AF3 PyMOL session (.pse).")
    ap.add_argument("--md-pse", type=Path, required=True, help="Input MD PyMOL session (.pse).")
    ap.add_argument("--out-pse", type=Path, required=True, help="Output combined PyMOL session (.pse).")
    ap.add_argument("--ref-obj", default=None, help="AF3 reference molecule (auto-detects holo_best_model / holo_best / first AF3 molecule).")
    ap.add_argument("--ref-chain", default="A", help="Reference chain ID for Kabsch CA alignment (default: A).")
    ap.add_argument("--af3-group", default="AF3", help="Top-level AF3 group name (default: AF3).")
    ap.add_argument("--md-group", default="MD", help="Top-level MD group name (default: MD).")
    ap.add_argument("--af3-enabled-subgroup", default="holo_best", help="AF3 subgroup enabled on open (fallback: first).")
    ap.add_argument("--md-enabled-subgroup", default="b1_holo_neut", help="MD subgroup armed inside disabled MD group (fallback: first).")
    ap.add_argument("--max-s1-rmsd", type=float, default=3.5, help="Reload verification max state-1 CA RMSD (A).")
    ap.add_argument("--max-last-rmsd", type=float, default=5.0, help="Reload verification max state-50/last CA RMSD (A).")
    ap.add_argument("--min-common-ca", type=int, default=20, help="Minimum common CA atoms for Kabsch alignment.")
    ap.add_argument("--verify-reload", dest="verify_reload", action="store_true", default=True, help="Reload and verify output .pse (default: enabled).")
    ap.add_argument("--no-verify", dest="verify_reload", action="store_false", help="Skip reload verification.")
    ap.add_argument("--report-json", type=Path, default=None, help="Optional JSON path to save build/verify report.")
    return ap


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    res = build_combined_pse(
        af3_pse=args.af3_pse,
        md_pse=args.md_pse,
        out_pse=args.out_pse,
        ref_obj=args.ref_obj,
        ref_chain=args.ref_chain,
        af3_group=args.af3_group,
        md_group=args.md_group,
        af3_enabled_subgroup=args.af3_enabled_subgroup,
        md_enabled_subgroup=args.md_enabled_subgroup,
        max_s1_rmsd=args.max_s1_rmsd,
        max_last_rmsd=args.max_last_rmsd,
        min_common_ca=args.min_common_ca,
        verify_reload=args.verify_reload,
    )
    if args.report_json:
        args.report_json.parent.mkdir(parents=True, exist_ok=True)
        args.report_json.write_text(json.dumps(res, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(res, indent=2))
    return 0 if res.get("passed") else 1


if __name__ == "__main__":
    raise SystemExit(main())
