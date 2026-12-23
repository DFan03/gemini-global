#!/usr/bin/env python3
"""Fail-closed protein-only DCD/PDB trajectory stripper using mdtraj.

Usage:
  Single file:
    strip_protein_dcd.py --dcd raw.dcd --top raw_solvated.pdb --out-dir out/ [--stem STEM] [--expect-chains N]
  Scan job output dir (e.g., post-MD before rsync):
    strip_protein_dcd.py --scan-out-dir /path/to/job/out [--top-suffix _solvated.pdb] [--expect-chains N]
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import struct
import sys
from typing import Any, Sequence

import numpy as np

FORBIDDEN_SOLVENT_RES = frozenset(
    {
        "HOH",
        "WAT",
        "TIP",
        "TIP3",
        "TIP4",
        "OPC",
        "SOL",
        "NA",
        "CL",
        "K",
        "MG",
        "CA",
        "ZN",
        "SOD",
        "CLA",
        "POT",
    }
)


def _read_dcd_header(dcd_path: Path) -> tuple[int, int]:
    """Read (n_frames_header, n_atoms) from a binary DCD file, raising ValueError if corrupt."""
    size = dcd_path.stat().st_size
    if size < 276:
        raise ValueError(f"DCD too small/truncated ({size} bytes): {dcd_path}")
    with dcd_path.open("rb") as fh:
        rec1 = fh.read(4)
        if len(rec1) < 4:
            raise ValueError(f"DCD missing first record marker: {dcd_path}")
        block_size = struct.unpack("<i", rec1)[0]
        if block_size == 84:
            endian = "<"
        elif struct.unpack(">i", rec1)[0] == 84:
            endian = ">"
        else:
            raise ValueError(f"DCD invalid header block size (corrupt magic): {dcd_path}")
        hdr = fh.read(84)
        if len(hdr) != 84 or hdr[:4] != b"CORD":
            raise ValueError(f"DCD invalid CORD magic header: {dcd_path}")
        n_frames_hdr = struct.unpack(f"{endian}i", hdr[4:8])[0]
        end1 = fh.read(4)
        if len(end1) != 4 or struct.unpack(f"{endian}i", end1)[0] != 84:
            raise ValueError(f"DCD corrupt end marker for CORD block: {dcd_path}")
        tlen_b = fh.read(4)
        if len(tlen_b) != 4:
            raise ValueError(f"DCD truncated before title block: {dcd_path}")
        tlen = struct.unpack(f"{endian}i", tlen_b)[0]
        if tlen < 0 or tlen > 1024 * 1024:
            raise ValueError(f"DCD invalid title block length ({tlen}): {dcd_path}")
        if len(fh.read(tlen)) != tlen:
            raise ValueError(f"DCD truncated in title block: {dcd_path}")
        t_end_b = fh.read(4)
        if len(t_end_b) != 4 or struct.unpack(f"{endian}i", t_end_b)[0] != tlen:
            raise ValueError(f"DCD corrupt title end marker: {dcd_path}")
        n_marker = fh.read(4)
        n_atoms_b = fh.read(4)
        n_end = fh.read(4)
        if len(n_marker) != 4 or len(n_atoms_b) != 4 or len(n_end) != 4:
            raise ValueError(f"DCD truncated in NATOM block: {dcd_path}")
        if struct.unpack(f"{endian}i", n_marker)[0] != 4 or struct.unpack(f"{endian}i", n_end)[0] != 4:
            raise ValueError(f"DCD corrupt NATOM record markers: {dcd_path}")
        n_atoms = struct.unpack(f"{endian}i", n_atoms_b)[0]
        if n_atoms <= 0:
            raise ValueError(f"DCD non-positive NATOM ({n_atoms}): {dcd_path}")
    return int(n_frames_hdr), int(n_atoms)


def _match_solvated_pdb(dcd_path: Path, top_suffix: str = "_solvated.pdb") -> Path:
    """Resolve strictly stem-matched <stem><top_suffix> beside <stem>.dcd."""
    if dcd_path.name.endswith("_protein.dcd"):
        raise ValueError(f"Refusing to re-strip an already stripped protein DCD: {dcd_path}")
    expected = dcd_path.with_name(f"{dcd_path.stem}{top_suffix}")
    if not expected.is_file():
        raise FileNotFoundError(
            f"Missing stem-matched topology PDB {expected.name} for {dcd_path.name} in {dcd_path.parent}"
        )
    return expected


def _cleanup_paths(*paths: Path) -> None:
    for p in paths:
        try:
            if p.exists():
                p.unlink()
        except OSError:
            pass


def strip_single_dcd(
    dcd_path: Path,
    top_path: Path,
    out_dir: Path,
    *,
    stem: str | None = None,
    expect_chains: int | None = None,
) -> dict[str, Any]:
    """Strip solvent/ions from a raw solvated DCD into <stem>_protein.{pdb,dcd} atomically.

    Preserves raw protein atom coordinates (no centering/superposition) so downstream
    tools can verify exact coordinate parity and run custom PBC unwrapping.
    """
    import mdtraj as md

    dcd_path = Path(dcd_path)
    top_path = Path(top_path)
    out_dir = Path(out_dir)
    if not dcd_path.is_file():
        raise FileNotFoundError(f"Missing DCD: {dcd_path}")
    if not top_path.is_file():
        raise FileNotFoundError(f"Missing topology PDB: {top_path}")

    out_stem = str(stem) if stem else dcd_path.stem
    out_dir.mkdir(parents=True, exist_ok=True)
    out_pdb = out_dir / f"{out_stem}_protein.pdb"
    out_dcd = out_dir / f"{out_stem}_protein.dcd"
    pid = os.getpid()
    tmp_pdb = out_dir / f".tmp_{pid}_{out_stem}_protein.pdb"
    tmp_dcd = out_dir / f".tmp_{pid}_{out_stem}_protein.dcd"

    try:
        raw_hdr_frames, dcd_n_atoms = _read_dcd_header(dcd_path)
        top_traj = md.load_pdb(str(top_path))
        top_n_atoms = int(top_traj.topology.n_atoms)
        if dcd_n_atoms != top_n_atoms:
            raise ValueError(
                f"Atom count mismatch: DCD has {dcd_n_atoms} atoms vs topology {top_path.name} has {top_n_atoms} atoms"
            )

        traj = md.load_dcd(str(dcd_path), top=top_traj.topology)
        if traj.n_atoms != top_n_atoms:
            raise ValueError(f"Loaded frame atom mismatch: {traj.n_atoms} vs topology {top_n_atoms}")
        if traj.n_frames <= 0:
            raise ValueError(f"DCD has 0 readable frames: {dcd_path}")
        if raw_hdr_frames > 0 and traj.n_frames != raw_hdr_frames:
            raise ValueError(
                f"Truncated DCD: header declares {raw_hdr_frames} frames, read {traj.n_frames} frames"
            )

        prot_idx = traj.topology.select("protein")
        if prot_idx is None or len(prot_idx) == 0:
            raise ValueError(f"No protein atoms selected in {top_path}")

        prot_traj = traj.atom_slice(prot_idx)
        bad_res = sorted(
            {
                r.name.upper()
                for r in prot_traj.topology.residues
                if r.is_water or r.name.upper() in FORBIDDEN_SOLVENT_RES
            }
        )
        if bad_res:
            raise ValueError(f"Solvent/ion residues leaked into protein selection: {bad_res}")

        n_chains_out = int(prot_traj.topology.n_chains)
        if expect_chains is not None and n_chains_out != int(expect_chains):
            raise ValueError(
                f"Chain count invariant failed: got {n_chains_out} chains, expected {int(expect_chains)}"
            )

        prot_traj[0].save_pdb(str(tmp_pdb))
        prot_traj.save_dcd(str(tmp_dcd))

        # Re-read output header and check finite coordinates before atomic replace
        out_hdr_frames, out_n_atoms = _read_dcd_header(tmp_dcd)
        if out_n_atoms != int(prot_traj.n_atoms):
            raise ValueError(f"Written protein DCD atom mismatch: {out_n_atoms} vs {prot_traj.n_atoms}")
        if out_hdr_frames != int(traj.n_frames):
            raise ValueError(f"Written protein DCD frame mismatch: {out_hdr_frames} vs {traj.n_frames}")
        if not np.isfinite(prot_traj.xyz).all():
            raise ValueError(f"Non-finite coordinates detected in stripped trajectory for {dcd_path}")

        # Verify frame 0 and last frame exact roundtrip diff (< 1e-4 nm)
        check_first = md.load_dcd(str(tmp_dcd), top=str(tmp_pdb), frame=0)
        check_last = md.load_dcd(str(tmp_dcd), top=str(tmp_pdb), frame=traj.n_frames - 1)
        diff_f0 = float(np.max(np.abs(prot_traj.xyz[0] - check_first.xyz[0])))
        diff_fl = float(np.max(np.abs(prot_traj.xyz[-1] - check_last.xyz[0])))
        if max(diff_f0, diff_fl) >= 1e-4:
            raise ValueError(f"Coordinate roundtrip drift too large: f0={diff_f0:.3e} nm, flast={diff_fl:.3e} nm")

        os.replace(tmp_pdb, out_pdb)
        os.replace(tmp_dcd, out_dcd)

        raw_bytes = int(dcd_path.stat().st_size)
        out_bytes = int(out_dcd.stat().st_size)
        pdb_bytes = int(out_pdb.stat().st_size)
        return {
            "status": "OK",
            "source_dcd": str(dcd_path),
            "source_top": str(top_path),
            "out_dcd": str(out_dcd),
            "out_pdb": str(out_pdb),
            "n_frames_in": int(traj.n_frames),
            "n_frames_out": int(prot_traj.n_frames),
            "n_atoms_in": int(top_n_atoms),
            "n_atoms_out": int(prot_traj.n_atoms),
            "n_chains_out": n_chains_out,
            "solvent_residues_found": bad_res,
            "raw_dcd_bytes": raw_bytes,
            "out_dcd_bytes": out_bytes,
            "out_pdb_bytes": pdb_bytes,
            "compression_ratio": round(raw_bytes / max(out_bytes, 1), 2),
            "max_abs_diff_f0_nm": diff_f0,
            "max_abs_diff_flast_nm": diff_fl,
        }
    except Exception:
        _cleanup_paths(tmp_pdb, tmp_dcd)
        raise


def scan_and_strip_out_dir(
    out_dir: Path,
    *,
    top_suffix: str = "_solvated.pdb",
    expect_chains: int | None = None,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Find all raw *.dcd under out_dir and strip each using its stem-matched topology PDB."""
    out_dir = Path(out_dir)
    if not out_dir.is_dir():
        msg = f"WARN [PROTEIN_DCD_STRIP_FAIL] Missing scan directory: {out_dir}"
        print(msg, file=sys.stderr, flush=True)
        return [], [msg]

    raw_dcds = sorted(
        p
        for p in out_dir.rglob("*.dcd")
        if p.is_file() and not p.name.endswith("_protein.dcd") and not p.name.startswith(".tmp_")
    )
    if not raw_dcds:
        msg = f"WARN [PROTEIN_DCD_STRIP_FAIL] No raw *.dcd found under {out_dir}"
        print(msg, file=sys.stderr, flush=True)
        return [], [msg]

    results: list[dict[str, Any]] = []
    errors: list[str] = []
    for dcd_p in raw_dcds:
        try:
            top_p = _match_solvated_pdb(dcd_p, top_suffix=top_suffix)
            res = strip_single_dcd(
                dcd_p,
                top_p,
                dcd_p.parent,
                stem=dcd_p.stem,
                expect_chains=expect_chains,
            )
            results.append(res)
            print(
                f"OK [PROTEIN_DCD_STRIP] {dcd_p.name} -> {Path(res['out_dcd']).name} "
                f"(frames={res['n_frames_out']}, atoms={res['n_atoms_out']}, chains={res['n_chains_out']}, "
                f"{res['out_dcd_bytes'] / 1e6:.2f} MB, {res['compression_ratio']}x)",
                flush=True,
            )
        except Exception as exc:
            msg = f"WARN [PROTEIN_DCD_STRIP_FAIL] {dcd_p}: {type(exc).__name__}: {exc}"
            print(msg, file=sys.stderr, flush=True)
            errors.append(msg)
    return results, errors


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dcd", type=Path, default=None, help="Input raw solvated DCD path.")
    ap.add_argument("--top", type=Path, default=None, help="Stem-matched solvated topology PDB path.")
    ap.add_argument("--out-dir", type=Path, default=None, help="Output directory for <stem>_protein.{dcd,pdb}.")
    ap.add_argument("--stem", default=None, help="Override output file stem.")
    ap.add_argument("--scan-out-dir", type=Path, default=None, help="Recursively scan and strip raw *.dcd files.")
    ap.add_argument("--top-suffix", default="_solvated.pdb", help="Topology suffix for --scan-out-dir matching.")
    ap.add_argument(
        "--expect-chains",
        "--expected-chains",
        dest="expect_chains",
        type=int,
        default=None,
        help="Optional required output protein chain count (e.g., 1 for apo monomer).",
    )
    return ap


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.scan_out_dir is not None:
        results, errors = scan_and_strip_out_dir(
            args.scan_out_dir,
            top_suffix=args.top_suffix,
            expect_chains=args.expect_chains,
        )
        print(json.dumps({"stripped": results, "errors": errors}))
        return 1 if errors else 0

    if not (args.dcd and args.top and args.out_dir):
        build_parser().error("Provide either --scan-out-dir OR all of --dcd, --top, --out-dir.")
    try:
        res = strip_single_dcd(
            args.dcd,
            args.top,
            args.out_dir,
            stem=args.stem,
            expect_chains=args.expect_chains,
        )
    except Exception as exc:
        print(
            f"WARN [PROTEIN_DCD_STRIP_FAIL] {args.dcd}: {type(exc).__name__}: {exc}",
            file=sys.stderr,
            flush=True,
        )
        return 1
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
