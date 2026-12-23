#!/usr/bin/env python3
"""Project-agnostic backbone CA-coordinate and canonical AA-sequence deduplication.

Pure stdlib module + CLI providing:
  - `ca_coord_hash(structure_path, decimals=2)`: deterministic SHA-256 over ATOM CA
    `(chain, resseq, x, y, z)` rounded to `decimals` (default `0.01 A`). Ignores
    headers, timestamps, author tags, B-factors, and occupancies; reads first model
    and primary altLoc only. Supports mmCIF (.cif/.mmcif) and PDB (.pdb/.ent).
  - `canonical_seq_key(seqs)`: normalized canonical key for a single AA sequence,
    sequence of chain sequences, or `{chain: seq}` mapping (returns `None` when
    any component is empty/missing so missing sequences never collide).
  - `deduplicate_by_ca_hash(items, path_key="pdb", done_ids=None, decimals=2)`:
    preserves relative ordering and prefers already-completed IDs.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import re
import shlex
from typing import Any, Mapping, Optional, Sequence

AA3TO1 = {
    "ALA": "A",
    "ARG": "R",
    "ASN": "N",
    "ASP": "D",
    "CYS": "C",
    "GLN": "Q",
    "GLU": "E",
    "GLY": "G",
    "HIS": "H",
    "HID": "H",
    "HIE": "H",
    "HIP": "H",
    "HSD": "H",
    "HSE": "H",
    "HSP": "H",
    "ILE": "I",
    "LEU": "L",
    "LYS": "K",
    "MET": "M",
    "MSE": "M",
    "PHE": "F",
    "PRO": "P",
    "SER": "S",
    "THR": "T",
    "TRP": "W",
    "TYR": "Y",
    "VAL": "V",
}


def canonical_seq_key(
    seqs: str | Sequence[Any] | Mapping[str, Any],
) -> Optional[str]:
    """Return normalized canonical key for AA sequence(s), or None if empty/missing."""
    if isinstance(seqs, Mapping):
        if not seqs:
            return None
        parts: list[str] = []
        for ch in sorted(seqs.keys(), key=str):
            s = str(seqs[ch] or "").strip().upper()
            if not s:
                return None
            parts.append(f"{str(ch).strip()}:{s}")
        return "|".join(parts)
    if isinstance(seqs, str):
        s = seqs.strip().upper()
        return s or None
    if isinstance(seqs, Sequence):
        if not seqs:
            return None
        norm: list[str] = []
        for item in seqs:
            s = str(item or "").strip().upper()
            if not s:
                return None
            norm.append(s)
        return "|".join(norm)
    raise TypeError(f"Unsupported seqs type for canonical_seq_key: {type(seqs).__name__}")


def _is_mmcif_file(path: Path) -> bool:
    suf = path.suffix.lower()
    if suf in (".cif", ".mmcif"):
        return True
    if suf in (".pdb", ".ent"):
        return False
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        for raw in fh:
            s = raw.strip()
            if not s or s.startswith("#"):
                continue
            return s.startswith("data_") or s == "loop_" or s.startswith("_")
    return False


def ca_coord_hash(structure_path: str | Path, decimals: int = 2) -> str:
    """Deterministic SHA-256 over ATOM CA (chain, resseq, x, y, z) rounded to `decimals`.

    Default `decimals=2` rounds coordinates to 0.01 A. Ignores headers, timestamps,
    author tags, B-factors, and occupancies; uses first model and primary altLoc only.
    """
    if decimals < 0 or decimals > 6:
        raise ValueError(f"decimals must be in [0, 6], got {decimals}")
    path = Path(structure_path)
    if not path.is_file():
        raise FileNotFoundError(f"Structure file not found for CA hash: {path}")

    fmt = f"{{:.{decimals}f}}"
    h = hashlib.sha256()
    n_ca = 0

    if _is_mmcif_file(path):
        cols: list[str] = []
        in_atom_loop = False
        reading_rows = False
        idx_grp = idx_atom = idx_ch = idx_seq = idx_x = idx_y = idx_z = -1
        idx_alt = idx_model = -1
        first_model: str | None = None
        ncols = 0

        def _bind_cols() -> None:
            nonlocal idx_grp, idx_atom, idx_ch, idx_seq, idx_x, idx_y, idx_z
            nonlocal idx_alt, idx_model, ncols
            if "group_PDB" not in cols:
                raise ValueError(f"mmCIF _atom_site missing group_PDB: {path}")
            idx_grp = cols.index("group_PDB")
            if "label_atom_id" in cols:
                idx_atom = cols.index("label_atom_id")
            elif "auth_atom_id" in cols:
                idx_atom = cols.index("auth_atom_id")
            else:
                raise ValueError(f"mmCIF _atom_site missing atom_id column: {path}")
            if "auth_asym_id" in cols:
                idx_ch = cols.index("auth_asym_id")
            elif "label_asym_id" in cols:
                idx_ch = cols.index("label_asym_id")
            else:
                raise ValueError(f"mmCIF _atom_site missing asym_id column: {path}")
            if "auth_seq_id" in cols:
                idx_seq = cols.index("auth_seq_id")
            elif "label_seq_id" in cols:
                idx_seq = cols.index("label_seq_id")
            else:
                raise ValueError(f"mmCIF _atom_site missing seq_id column: {path}")
            idx_x = cols.index("Cartn_x")
            idx_y = cols.index("Cartn_y")
            idx_z = cols.index("Cartn_z")
            idx_alt = cols.index("label_alt_id") if "label_alt_id" in cols else -1
            idx_model = cols.index("pdbx_PDB_model_num") if "pdbx_PDB_model_num" in cols else -1
            ncols = len(cols)

        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            for raw in fh:
                line = raw.strip()
                if not line or line.startswith("#"):
                    if reading_rows:
                        break
                    continue
                if line == "loop_":
                    if reading_rows:
                        break
                    cols = []
                    in_atom_loop = False
                    continue
                if line.startswith("data_"):
                    if reading_rows:
                        break
                    continue
                if line.startswith("_atom_site."):
                    if reading_rows:
                        break
                    in_atom_loop = True
                    cols.append(line.split(".", 1)[1].split()[0])
                    continue
                if in_atom_loop:
                    if line.startswith("_"):
                        if reading_rows:
                            break
                        continue
                    if not reading_rows:
                        _bind_cols()
                        reading_rows = True
                    if not line.startswith("ATOM"):
                        continue
                    toks = line.split()
                    if len(toks) != ncols:
                        toks = shlex.split(line)
                    if len(toks) < ncols:
                        raise ValueError(
                            f"Malformed mmCIF _atom_site row in {path}: got {len(toks)} cols, expected {ncols}"
                        )
                    if toks[idx_grp] != "ATOM" or toks[idx_atom] != "CA":
                        continue
                    if idx_alt >= 0 and toks[idx_alt] not in (".", "?", "A"):
                        continue
                    if idx_model >= 0:
                        mval = toks[idx_model]
                        if first_model is None:
                            first_model = mval
                        elif mval != first_model:
                            continue
                    ch = "" if toks[idx_ch] in (".", "?") else toks[idx_ch]
                    resseq = toks[idx_seq]
                    x = round(float(toks[idx_x]), decimals) + 0.0
                    y = round(float(toks[idx_y]), decimals) + 0.0
                    z = round(float(toks[idx_z]), decimals) + 0.0
                    h.update(f"{ch}:{resseq}:{fmt.format(x)}:{fmt.format(y)}:{fmt.format(z)}\n".encode("ascii"))
                    n_ca += 1
        if not cols:
            raise ValueError(f"No _atom_site loop found in mmCIF: {path}")
    else:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if line.startswith("ENDMDL") and n_ca > 0:
                    break
                if not line.startswith("ATOM  "):
                    continue
                if line[12:16].strip() != "CA":
                    continue
                if len(line) > 16 and line[16:17] not in (" ", "A"):
                    continue
                ch = line[21:22].strip()
                resseq = line[22:26].strip()
                x = round(float(line[30:38]), decimals) + 0.0
                y = round(float(line[38:46]), decimals) + 0.0
                z = round(float(line[46:54]), decimals) + 0.0
                h.update(f"{ch}:{resseq}:{fmt.format(x)}:{fmt.format(y)}:{fmt.format(z)}\n".encode("ascii"))
                n_ca += 1

    if n_ca == 0:
        raise ValueError(f"No ATOM CA records found in structure: {path}")
    return h.hexdigest()


def read_chain_sequences_from_cif(cif_path: str | Path) -> dict[str, str]:
    """Extract per-chain 1-letter AA sequences from _atom_site CA records in an mmCIF."""
    chains: dict[str, dict[int, str]] = {}
    cols: list[str] = []
    in_atom = False
    with open(cif_path, "r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            s = line.strip()
            if s.startswith("_atom_site."):
                cols.append(s.split(".", 1)[1].strip())
                in_atom = True
                continue
            if in_atom and (s.startswith("ATOM") or s.startswith("HETATM")):
                parts = s.split()
                if len(parts) < len(cols):
                    continue
                row = dict(zip(cols, parts))
                atom_name = row.get("label_atom_id") or row.get("auth_atom_id")
                if atom_name != "CA":
                    continue
                ch = row.get("label_asym_id") or row.get("auth_asym_id") or "?"
                seq_raw = row.get("label_seq_id") or row.get("auth_seq_id") or "0"
                digits = re.sub(r"\D+", "", str(seq_raw))
                if not digits:
                    continue
                rn = int(digits)
                comp = (row.get("label_comp_id") or row.get("auth_comp_id") or "UNK").upper()
                chains.setdefault(ch, {})[rn] = AA3TO1.get(comp, "X")
            elif in_atom and s == "#":
                break
    return {
        ch: "".join(res_aa for _, res_aa in sorted(res_map.items()))
        for ch, res_map in sorted(chains.items())
    }


def deduplicate_by_ca_hash(
    items: Sequence[Mapping[str, Any]],
    *,
    path_key: str = "pdb",
    id_key: str = "id",
    done_ids: set[str] | None = None,
    decimals: int = 2,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Deduplicate items by exact CA-coordinate SHA-256 while preserving relative order."""
    done_set = set(done_ids or ())
    groups: dict[str, list[tuple[int, dict[str, Any]]]] = defaultdict(list)
    for idx, raw in enumerate(items):
        item = dict(raw)
        hx = ca_coord_hash(item[path_key], decimals=decimals)
        groups[hx].append((idx, item))

    keep_by_idx: dict[int, dict[str, Any]] = {}
    duplicates: list[dict[str, str]] = []
    n_dup_groups = 0
    max_group_size = 0
    n_done_preferred = 0

    for hx, members in groups.items():
        if len(members) > max_group_size:
            max_group_size = len(members)
        if len(members) > 1:
            n_dup_groups += 1
        chosen = None
        for idx, item in members:
            if str(item.get(id_key, "")) in done_set:
                chosen = (idx, item)
                n_done_preferred += 1
                break
        if chosen is None:
            chosen = members[0]
        keep_by_idx[chosen[0]] = chosen[1]
        canonical_id = str(chosen[1].get(id_key, ""))
        for idx, item in members:
            if idx != chosen[0]:
                duplicates.append(
                    {
                        "id": str(item.get(id_key, "")),
                        "duplicate_of": canonical_id,
                        "ca_hash": hx,
                    }
                )

    deduped = [keep_by_idx[i] for i in sorted(keep_by_idx.keys())]
    stats = {
        "n_in": len(items),
        "n_unique": len(deduped),
        "n_duplicates": len(duplicates),
        "n_dup_groups": n_dup_groups,
        "max_group_size": max_group_size,
        "n_done_preferred": n_done_preferred,
        "duplicates": duplicates,
    }
    return deduped, stats


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--hash", nargs="+", default=None, help="Structure PDB/mmCIF path(s) to hash.")
    ap.add_argument("--decimals", type=int, default=2, help="Coordinate rounding decimals (default 2 = 0.01 A).")
    ap.add_argument("--seq-key", nargs="+", default=None, help="Sequence string(s) to canonicalize.")
    ap.add_argument("--dedup-json", type=Path, default=None, help="JSON list of items to dedup by CA hash.")
    ap.add_argument("--path-key", default="pdb", help="Structure path field name for --dedup-json.")
    ap.add_argument("--id-key", default="id", help="Identifier field name for --dedup-json.")
    return ap


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.hash:
        entries = []
        seen: dict[str, str] = {}
        duplicates = []
        for p in args.hash:
            hx = ca_coord_hash(p, decimals=args.decimals)
            entries.append({"path": p, "ca_hash": hx})
            if hx in seen:
                duplicates.append({"path": p, "duplicate_of": seen[hx], "ca_hash": hx})
            else:
                seen[hx] = p
        print(
            json.dumps(
                {
                    "decimals": args.decimals,
                    "files": entries,
                    "n_unique": len(seen),
                    "duplicates": duplicates,
                },
                indent=2,
            )
        )
        return 0

    if args.seq_key:
        seq_input: str | list[str] = args.seq_key[0] if len(args.seq_key) == 1 else args.seq_key
        print(json.dumps({"canonical_seq_key": canonical_seq_key(seq_input)}))
        return 0

    if args.dedup_json:
        items = json.loads(args.dedup_json.read_text(encoding="utf-8"))
        deduped, stats = deduplicate_by_ca_hash(
            items,
            path_key=args.path_key,
            id_key=args.id_key,
            decimals=args.decimals,
        )
        print(json.dumps({"stats": stats, "kept": deduped}, indent=2))
        return 0

    build_parser().error("Provide one of --hash, --seq-key, or --dedup-json.")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
