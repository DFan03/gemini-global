#!/usr/bin/env python3
"""Extract PyMOL-style cartoon JSON from PDB or mmCIF structures.

Pure Python standard-library extractor producing coordinates, backbone H-bond
and C-alpha-inferred secondary structure ("H"/"S"/"L"), 6-membered SNFG
pyranose rings, inter-chain hydrogen bonds, and clash contacts compatible with
KryptonCartoonViewer.
"""

from __future__ import annotations

import argparse
import json
import math
import shlex
from collections import defaultdict, deque
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Sequence

SNFG_COLORS: dict[str, str] = {
    "NAG": "#2e6fd9",
    "NDG": "#2e6fd9",
    "MAN": "#2aa85b",
    "BMA": "#2aa85b",
    "FUC": "#e03e3e",
    "FUL": "#e03e3e",
    "GAL": "#f0b429",
    "GLA": "#f0b429",
    "SIA": "#a855f7",
    "NEU": "#a855f7",
    "HEX": "#d97706",
}

SUGAR_RESNAMES: frozenset[str] = frozenset(
    {
        "NAG",
        "NDG",
        "MAN",
        "BMA",
        "FUC",
        "FUL",
        "GAL",
        "GLA",
        "SIA",
        "NEU",
        "GLC",
        "BGC",
        "XYP",
        "XYS",
    }
)

PROTEIN_RESNAMES: frozenset[str] = frozenset(
    {
        "ALA",
        "ARG",
        "ASN",
        "ASP",
        "CYS",
        "GLN",
        "GLU",
        "GLY",
        "HIS",
        "HSD",
        "HSE",
        "HSP",
        "ILE",
        "LEU",
        "LYS",
        "MET",
        "MSE",
        "PHE",
        "PRO",
        "SER",
        "THR",
        "TRP",
        "TYR",
        "VAL",
    }
)


@dataclass(frozen=True)
class AtomRecord:
    """Single heavy atom record parsed from PDB or mmCIF (Å)."""

    chain: str
    resnum: int
    resname: str
    atom_name: str
    element: str
    x: float
    y: float
    z: float
    is_het: bool = False


def _dist(a: Sequence[float], b: Sequence[float]) -> float:
    dx = a[0] - b[0]
    dy = a[1] - b[1]
    dz = a[2] - b[2]
    return math.sqrt(dx * dx + dy * dy + dz * dz)


def _angle_deg(a: Sequence[float], b: Sequence[float], c: Sequence[float]) -> float:
    ux, uy, uz = a[0] - b[0], a[1] - b[1], a[2] - b[2]
    vx, vy, vz = c[0] - b[0], c[1] - b[1], c[2] - b[2]
    nu = math.sqrt(ux * ux + uy * uy + uz * uz)
    nv = math.sqrt(vx * vx + vy * vy + vz * vz)
    if nu < 1e-6 or nv < 1e-6:
        return 0.0
    cos_t = (ux * vx + uy * vy + uz * vz) / (nu * nv)
    cos_t = max(-1.0, min(1.0, cos_t))
    return math.degrees(math.acos(cos_t))


def _infer_element(atom_name: str, raw_elem: str = "") -> str:
    el = raw_elem.strip().upper()
    if el and el not in (".", "?"):
        return el
    cleaned = "".join(ch for ch in atom_name.strip() if ch.isalpha())
    return cleaned[0].upper() if cleaned else "C"


def parse_pdb(text: str) -> list[AtomRecord]:
    """Parse heavy atoms from PDB ATOM/HETATM records (first model only)."""
    atoms: list[AtomRecord] = []
    for line in text.splitlines():
        rec = line[:6].strip()
        if rec == "ENDMDL" and atoms:
            break
        if rec not in ("ATOM", "HETATM") or len(line) < 54:
            continue
        atom_name = line[12:16].strip()
        resname = line[17:20].strip().upper()
        chain = line[21].strip() or "A"
        res_str = line[22:26].strip()
        if not res_str:
            continue
        resnum = int(res_str)
        x = float(line[30:38])
        y = float(line[38:46])
        z = float(line[46:54])
        raw_elem = line[76:78] if len(line) >= 78 else ""
        elem = _infer_element(atom_name, raw_elem)
        if elem == "H":
            continue
        atoms.append(
            AtomRecord(
                chain=chain,
                resnum=resnum,
                resname=resname,
                atom_name=atom_name,
                element=elem,
                x=x,
                y=y,
                z=z,
                is_het=(rec == "HETATM"),
            )
        )
    return atoms


def parse_mmcif(text: str) -> list[AtomRecord]:
    """Parse heavy atoms from mmCIF _atom_site loop (first model only)."""
    lines = text.splitlines()
    n = len(lines)
    atoms: list[AtomRecord] = []
    i = 0
    while i < n:
        if lines[i].strip() != "loop_":
            i += 1
            continue
        j = i + 1
        cols: list[str] = []
        while j < n and lines[j].lstrip().startswith("_atom_site."):
            cols.append(lines[j].strip())
            j += 1
        if not cols:
            i += 1
            continue
        col_idx = {c: idx for idx, c in enumerate(cols)}
        k = j
        first_model: str | None = None
        while k < n:
            raw = lines[k].strip()
            if not raw or raw.startswith("#"):
                k += 1
                continue
            if raw == "loop_" or raw.startswith("_") or raw.startswith("data_"):
                break
            tokens = shlex.split(raw)
            if len(tokens) < len(cols):
                k += 1
                continue
            m_idx = col_idx.get("_atom_site.pdbx_PDB_model_num")
            if m_idx is not None:
                m_val = tokens[m_idx]
                if first_model is None:
                    first_model = m_val
                elif m_val != first_model:
                    k += 1
                    continue

            def _get(*names: str, default: str = "") -> str:
                for nm in names:
                    idx = col_idx.get(nm)
                    if idx is not None and tokens[idx] not in (".", "?"):
                        return tokens[idx]
                return default

            group = _get("_atom_site.group_PDB", default="ATOM").upper()
            atom_name = _get("_atom_site.label_atom_id", "_atom_site.auth_atom_id")
            resname = _get("_atom_site.label_comp_id", "_atom_site.auth_comp_id").upper()
            chain = _get("_atom_site.auth_asym_id", "_atom_site.label_asym_id", default="A")
            seq_str = _get("_atom_site.auth_seq_id", "_atom_site.label_seq_id", default="0")
            elem = _infer_element(atom_name, _get("_atom_site.type_symbol"))
            if elem != "H":
                try:
                    resnum = int(seq_str)
                    x = float(_get("_atom_site.Cartn_x"))
                    y = float(_get("_atom_site.Cartn_y"))
                    z = float(_get("_atom_site.Cartn_z"))
                    atoms.append(
                        AtomRecord(
                            chain=chain,
                            resnum=resnum,
                            resname=resname,
                            atom_name=atom_name,
                            element=elem,
                            x=x,
                            y=y,
                            z=z,
                            is_het=(group == "HETATM"),
                        )
                    )
                except ValueError:
                    pass
            k += 1
        i = k
    return atoms


def parse_structure_file(path: Path) -> list[AtomRecord]:
    """Load heavy atoms from a .pdb or .cif/.mmcif structure file."""
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() in (".cif", ".mmcif") or "_atom_site." in text:
        return parse_mmcif(text)
    return parse_pdb(text)


def infer_secondary_structure(residues: Sequence[dict]) -> list[str]:
    """Infer per-residue secondary structure ('H', 'S', 'L') from backbone/CA geometry.

    Each residue dict must contain 'ca': (x, y, z) and may optionally contain
    backbone 'n' and 'o': (x, y, z) for hydrogen-bond assisted assignment.
    """
    n = len(residues)
    if n == 0:
        return []
    if n < 3:
        return ["L"] * n

    ca = [r["ca"] for r in residues]
    raw = ["L"] * n

    # 1. Backbone H-bond signals when N and O coordinates are available
    hb_helix = [False] * n
    hb_sheet = [False] * n
    has_bb = all("n" in r and "o" in r for r in residues)
    if has_bb:
        for i in range(n - 4):
            d_on = _dist(residues[i]["o"], residues[i + 4]["n"])
            if 2.4 <= d_on <= 3.5:
                for k in range(i + 1, i + 4):
                    hb_helix[k] = True
        for i in range(n):
            for j in range(i + 5, n):
                d1 = _dist(residues[i]["o"], residues[j]["n"])
                d2 = _dist(residues[j]["o"], residues[i]["n"])
                if (2.4 <= d1 <= 3.55 and 2.4 <= d2 <= 3.55) or (
                    j + 2 < n
                    and 2.4 <= _dist(residues[i]["o"], residues[j]["n"]) <= 3.55
                    and 2.4 <= _dist(residues[i + 2]["n"], residues[j]["o"]) <= 3.55
                ):
                    hb_sheet[i] = True
                    hb_sheet[j] = True

    # 2. C-alpha geometry (d13, d14 window, bending angle) + H-bond fusion
    for i in range(n):
        d13_prev = _dist(ca[i - 2], ca[i]) if i >= 2 else None
        d13_mid = _dist(ca[i - 1], ca[i + 1]) if (1 <= i <= n - 2) else None
        d13_next = _dist(ca[i], ca[i + 2]) if i + 2 < n else None
        if i >= 1 and _dist(ca[i - 1], ca[i]) > 4.8:
            d13_mid = None
        if i + 1 < n and _dist(ca[i], ca[i + 1]) > 4.8:
            d13_mid = None

        d14s = [
            d
            for d in (
                _dist(ca[i - 3], ca[i]) if i >= 3 else None,
                _dist(ca[i - 2], ca[i + 1]) if (i >= 2 and i + 1 < n) else None,
                _dist(ca[i - 1], ca[i + 2]) if (i >= 1 and i + 2 < n) else None,
                _dist(ca[i], ca[i + 3]) if i + 3 < n else None,
            )
            if d is not None
        ]
        d13s = [d for d in (d13_prev, d13_mid, d13_next) if d is not None]
        ang = _angle_deg(ca[i - 1], ca[i], ca[i + 1]) if (1 <= i <= n - 2) else None

        is_h = False
        if d13_mid is not None and d14s:
            min14 = min(d14s)
            avg14 = sum(d14s) / len(d14s)
            if 4.7 <= d13_mid <= 6.0 and min14 <= 6.0 and avg14 <= 6.4 and (
                ang is None or 75.0 <= ang <= 108.0
            ):
                is_h = True
        elif d13s and d14s:
            if 4.7 <= (sum(d13s) / len(d13s)) <= 5.95 and min(d14s) <= 5.8:
                is_h = True
        if not is_h and hb_helix[i] and d13s and min(d13s) <= 6.1:
            is_h = True

        is_s = False
        if not is_h:
            if d13_mid is not None and d13_mid >= 6.15 and (ang is None or ang >= 106.0):
                if not d14s or max(d14s) >= 8.2:
                    is_s = True
            elif d13s and max(d13s) >= 6.2 and d14s and max(d14s) >= 8.5 and (
                ang is None or ang >= 105.0
            ):
                is_s = True
            elif hb_sheet[i] and d13s and max(d13s) >= 6.0:
                is_s = True

        raw[i] = "H" if is_h else ("S" if is_s else "L")

    # 3. Single-residue gap bridging & >=3 run-length smoothing
    res = list(raw)
    for i in range(1, n - 1):
        if res[i] == "L" and res[i - 1] == res[i + 1] and res[i - 1] in ("H", "S"):
            res[i] = res[i - 1]

    i = 0
    while i < n:
        j = i
        while j < n and res[j] == res[i]:
            j += 1
        if res[i] in ("H", "S") and (j - i) < 3:
            for k in range(i, j):
                res[k] = "L"
        i = j
    return res


def detect_pyranose_rings(
    glycan_atoms: Sequence[Sequence],
    glycan_bonds: Sequence[Sequence[int]],
) -> list[dict]:
    """Detect 6-membered pyranose rings from glycan bonds and assign SNFG CCD types.

    Each atom in glycan_atoms is [x, y, z, elem, (res_idx), (ccd)].
    Returns list of dicts: {indices, ccd, color, res_idx}.
    """
    n_atoms = len(glycan_atoms)
    if n_atoms < 6 or not glycan_bonds:
        return []

    adj: dict[int, set[int]] = defaultdict(set)
    for i, j in glycan_bonds:
        if 0 <= i < n_atoms and 0 <= j < n_atoms and i != j:
            adj[i].add(j)
            adj[j].add(i)

    cycles: list[list[int]] = []
    seen_sets: set[tuple[int, ...]] = set()
    for start in range(n_atoms):
        def _dfs(curr: int, path: list[int]) -> None:
            if len(path) == 6:
                if start in adj[curr]:
                    key = tuple(sorted(path))
                    if key not in seen_sets:
                        seen_sets.add(key)
                        cycles.append(list(path))
                return
            for nxt in adj[curr]:
                if nxt > start and nxt not in path:
                    _dfs(nxt, path + [nxt])

        _dfs(start, [start])

    # Keep true pyranose-like rings (at least 5 C and 1 O, or 6 heavy ring atoms)
    pyranoses: list[list[int]] = []
    for cyc in cycles:
        elems = [str(glycan_atoms[idx][3]).upper() for idx in cyc]
        if elems.count("O") == 1 and elems.count("C") == 5:
            pyranoses.append(cyc)

    atom_to_ring: dict[int, int] = {}
    for ri, cyc in enumerate(pyranoses):
        for a in cyc:
            atom_to_ring[a] = ri

    ring_adj: dict[int, set[int]] = defaultdict(set)
    for ri, cyc in enumerate(pyranoses):
        q: deque[tuple[int, int]] = deque((a, 0) for a in cyc)
        vis = set(cyc)
        while q:
            u, depth = q.popleft()
            if depth >= 3:
                continue
            for v in adj[u]:
                if v in atom_to_ring and atom_to_ring[v] != ri:
                    ring_adj[ri].add(atom_to_ring[v])
                elif v not in vis:
                    vis.add(v)
                    q.append((v, depth + 1))

    # First pass: explicit CCD, NAc (NAG), or 6-deoxy (FUC)
    prelim_ccds: list[str] = []
    for cyc in pyranoses:
        explicit = None
        for idx in cyc:
            if len(glycan_atoms[idx]) >= 6 and glycan_atoms[idx][5]:
                cand = str(glycan_atoms[idx][5]).upper()
                if cand in SNFG_COLORS:
                    explicit = cand
                    break
        if explicit:
            prelim_ccds.append(explicit)
            continue

        has_n = any(
            str(glycan_atoms[nb][3]).upper() == "N"
            for idx in cyc
            for nb in adj[idx]
            if nb not in cyc
        )
        if has_n:
            prelim_ccds.append("NAG")
            continue

        c_exos = [
            nb
            for idx in cyc
            for nb in adj[idx]
            if nb not in cyc and str(glycan_atoms[nb][3]).upper() == "C"
        ]
        c6_has_o = any(
            str(glycan_atoms[nb][3]).upper() == "O"
            for c_idx in c_exos
            for nb in adj[c_idx]
            if nb not in cyc
        )
        if c_exos and not c6_has_o:
            prelim_ccds.append("FUC")
        else:
            prelim_ccds.append("HEX")

    out: list[dict] = []
    for ri, cyc in enumerate(pyranoses):
        ccd = prelim_ccds[ri]
        if ccd == "HEX":
            nbs = sorted(ring_adj[ri])
            # Terminal hexose attached exclusively to an antennary NAG -> GAL
            if len(nbs) == 1 and prelim_ccds[nbs[0]] == "NAG":
                nag_res = (
                    int(glycan_atoms[pyranoses[nbs[0]][0]][4])
                    if len(glycan_atoms[pyranoses[nbs[0]][0]]) >= 5
                    else nbs[0]
                )
                ccd = "GAL" if nag_res >= 2 else "BMA"
            else:
                ccd = "MAN"
        res_idx = (
            int(glycan_atoms[cyc[0]][4])
            if len(glycan_atoms[cyc[0]]) >= 5 and glycan_atoms[cyc[0]][4] is not None
            else ri
        )
        out.append(
            {
                "indices": cyc,
                "ccd": ccd,
                "color": SNFG_COLORS.get(ccd, SNFG_COLORS["HEX"]),
                "res_idx": res_idx,
            }
        )
    return out


def _domain_tag(resnum: int) -> str:
    if 574 <= resnum <= 636:
        return "S4"
    if 637 <= resnum <= 656:
        return "LINK"
    if resnum >= 657:
        return "CTLD"
    return "DOM"


def _group_chain_residues(atoms: Iterable[AtomRecord]) -> list[dict]:
    by_res: dict[int, dict] = {}
    for a in atoms:
        if a.resname not in PROTEIN_RESNAMES and a.is_het:
            continue
        entry = by_res.setdefault(
            a.resnum,
            {"resnum": a.resnum, "resname": a.resname, "atoms": []},
        )
        entry["atoms"].append(a)
        if a.atom_name == "CA":
            entry["ca"] = (a.x, a.y, a.z)
        elif a.atom_name == "N":
            entry["n"] = (a.x, a.y, a.z)
        elif a.atom_name == "O":
            entry["o"] = (a.x, a.y, a.z)
    ordered = [by_res[r] for r in sorted(by_res) if "ca" in by_res[r]]
    return ordered


def extract_cartoon_json(
    atoms: Sequence[AtomRecord],
    target_chain: str = "A",
    binder_chain: str = "B",
    glycan_chains: Sequence[str] | None = None,
    anchor_resi: int | None = 624,
    center_on_anchor: bool = True,
    hbond_cutoff: float = 3.5,
    clash_cutoff: float = 3.0,
) -> dict:
    """Convert AtomRecords into KryptonCartoonViewer-compatible cartoon JSON."""
    t_atoms = [a for a in atoms if a.chain == target_chain and not a.is_het]
    b_atoms = [a for a in atoms if a.chain == binder_chain and not a.is_het]

    gly_set = set(glycan_chains) if glycan_chains else None
    g_atoms = [
        a
        for a in atoms
        if (a.resname in SUGAR_RESNAMES)
        and (gly_set is None or a.chain in gly_set)
    ]

    anchor_atoms = (
        [a for a in t_atoms if a.resnum == anchor_resi]
        if anchor_resi is not None
        else []
    )
    if center_on_anchor and anchor_atoms:
        cx = sum(a.x for a in anchor_atoms) / len(anchor_atoms)
        cy = sum(a.y for a in anchor_atoms) / len(anchor_atoms)
        cz = sum(a.z for a in anchor_atoms) / len(anchor_atoms)
    else:
        cx, cy, cz = 0.0, 0.0, 0.0

    def _rc(a: AtomRecord) -> list[float]:
        return [round(a.x - cx, 2), round(a.y - cy, 2), round(a.z - cz, 2)]

    t_res = _group_chain_residues(t_atoms)
    b_res = _group_chain_residues(b_atoms)
    t_ss = infer_secondary_structure(t_res)
    b_ss = infer_secondary_structure(b_res)

    ca_a = [
        [
            round(r["ca"][0] - cx, 2),
            round(r["ca"][1] - cy, 2),
            round(r["ca"][2] - cz, 2),
            r["resnum"],
            r["resname"],
            _domain_tag(r["resnum"]),
            ss,
        ]
        for r, ss in zip(t_res, t_ss)
    ]
    ca_b = [
        [
            round(r["ca"][0] - cx, 2),
            round(r["ca"][1] - cy, 2),
            round(r["ca"][2] - cz, 2),
            r["resnum"],
            r["resname"],
            ss,
        ]
        for r, ss in zip(b_res, b_ss)
    ]

    n624 = [[*_rc(a), a.atom_name, a.element] for a in anchor_atoms]
    n624_bonds: list[list[int]] = []
    for i in range(len(anchor_atoms)):
        for j in range(i + 1, len(anchor_atoms)):
            d = _dist(
                (anchor_atoms[i].x, anchor_atoms[i].y, anchor_atoms[i].z),
                (anchor_atoms[j].x, anchor_atoms[j].y, anchor_atoms[j].z),
            )
            if 1.05 <= d <= 1.70:
                n624_bonds.append([i, j])

    # Glycan residues indexed cleanly in appearance order
    gly_res_keys: dict[tuple[str, int], int] = {}
    glycan_atoms: list[list] = []
    for a in g_atoms:
        key = (a.chain, a.resnum)
        if key not in gly_res_keys:
            gly_res_keys[key] = len(gly_res_keys)
        glycan_atoms.append(
            [*_rc(a), a.element, gly_res_keys[key], a.resname]
        )

    glycan_bonds: list[list[int]] = []
    for i in range(len(g_atoms)):
        for j in range(i + 1, len(g_atoms)):
            d = _dist(
                (g_atoms[i].x, g_atoms[i].y, g_atoms[i].z),
                (g_atoms[j].x, g_atoms[j].y, g_atoms[j].z),
            )
            if 1.05 <= d <= 1.85:
                glycan_bonds.append([i, j])

    glycan_link: list[list[float]] = []
    if anchor_atoms and g_atoms:
        nd2 = [a for a in anchor_atoms if a.atom_name == "ND2"] or anchor_atoms
        best: tuple[float, AtomRecord, AtomRecord] | None = None
        for aa in nd2:
            for ga in g_atoms:
                d = _dist((aa.x, aa.y, aa.z), (ga.x, ga.y, ga.z))
                if d <= 2.1 and (best is None or d < best[0]):
                    best = (d, aa, ga)
        if best is not None:
            glycan_link.append([*_rc(best[1]), *_rc(best[2])])

    glycan_rings = detect_pyranose_rings(glycan_atoms, glycan_bonds)

    # Inter-chain H-bonds (binder N/O to target/glycan N/O) and clashes
    hbonds: list[list] = []
    clashes: list[list] = []
    b_heavy = b_atoms
    for ba in b_heavy:
        for ta in t_atoms:
            d = _dist((ba.x, ba.y, ba.z), (ta.x, ta.y, ta.z))
            if d < clash_cutoff:
                clashes.append([*_rc(ba), *_rc(ta), round(d, 2)])
            elif (
                d <= hbond_cutoff
                and ba.element in ("N", "O")
                and ta.element in ("N", "O")
            ):
                hbonds.append([*_rc(ba), *_rc(ta), round(d, 2), "s4"])
        for ga in g_atoms:
            d = _dist((ba.x, ba.y, ba.z), (ga.x, ga.y, ga.z))
            if d < clash_cutoff:
                clashes.append([*_rc(ba), *_rc(ga), round(d, 2)])
            elif (
                d <= hbond_cutoff
                and ba.element in ("N", "O")
                and ga.element in ("N", "O")
            ):
                hbonds.append([*_rc(ba), *_rc(ga), round(d, 2), "gly"])

    hbonds.sort(key=lambda item: item[6])
    clashes.sort(key=lambda item: item[6])

    return {
        "ca_a": ca_a,
        "ca_b": ca_b,
        "n624": n624,
        "n624_bonds": n624_bonds,
        "glycan_atoms": glycan_atoms,
        "glycan_bonds": glycan_bonds,
        "glycan_link": glycan_link,
        "glycan_rings": glycan_rings,
        "hbonds": hbonds,
        "clashes": clashes,
        "meta": {
            "ca_a_n": len(ca_a),
            "ca_b_n": len(ca_b),
            "glycan_atoms_n": len(glycan_atoms),
            "glycan_rings_n": len(glycan_rings),
            "hbonds_n": len(hbonds),
            "clashes_n": len(clashes),
        },
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Extract PyMOL-style cartoon JSON from PDB/mmCIF."
    )
    parser.add_argument("--input", required=True, type=Path, help="Input .pdb/.cif file")
    parser.add_argument("--output", required=True, type=Path, help="Output .json path")
    parser.add_argument("--target-chain", default="A", help="Target chain ID")
    parser.add_argument("--binder-chain", default="B", help="Binder chain ID")
    parser.add_argument(
        "--glycan-chain",
        nargs="*",
        default=None,
        help="Optional glycan chain IDs",
    )
    parser.add_argument(
        "--anchor-resi",
        type=int,
        default=624,
        help="Anchor residue number on target chain",
    )
    parser.add_argument("--hbond-cutoff", type=float, default=3.5)
    parser.add_argument("--clash-cutoff", type=float, default=3.0)
    args = parser.parse_args(argv)

    atoms = parse_structure_file(args.input)
    payload = extract_cartoon_json(
        atoms,
        target_chain=args.target_chain,
        binder_chain=args.binder_chain,
        glycan_chains=args.glycan_chain,
        anchor_resi=args.anchor_resi,
        hbond_cutoff=args.hbond_cutoff,
        clash_cutoff=args.clash_cutoff,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
