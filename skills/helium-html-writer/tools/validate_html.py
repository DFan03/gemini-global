#!/usr/bin/env python3
"""Helium HTML5 validator delegating DOM, zero-CDN, and privacy checks to Argon's argon_audit.py."""
from __future__ import annotations

import argparse
import pathlib
import subprocess
import sys


REPO_ROOT = pathlib.Path(__file__).resolve().parents[3]
ARGON_AUDIT = REPO_ROOT / "agents" / "argon-reviewer" / "tools" / "argon_audit.py"


def main(argv: list[str] | None = None) -> int:
    """Validate one or more HTML files via argon_audit.py --check-html plus byte-size floor."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("html_files", nargs="+", type=pathlib.Path, help="HTML5 files to validate")
    parser.add_argument(
        "--min-bytes",
        type=int,
        default=256,
        help="Minimum expected file size in bytes to catch truncated writes (default: 256)",
    )
    parser.add_argument("--json", action="store_true", help="Forward --json to argon_audit.py")
    args = parser.parse_args(argv)

    for html_file in args.html_files:
        if not html_file.is_file():
            print(f"VERDICT: NEEDS_FIX ({html_file}: file not found)")
            return 1
        size = html_file.stat().st_size
        if size < args.min_bytes:
            print(
                f"VERDICT: NEEDS_FIX ({html_file}: {size} bytes < --min-bytes {args.min_bytes})"
            )
            return 1

    cmd = [sys.executable, str(ARGON_AUDIT), "--check-html", *[str(p) for p in args.html_files]]
    if args.json:
        cmd.append("--json")
    completed = subprocess.run(cmd, check=False)
    return completed.returncode


if __name__ == "__main__":
    sys.exit(main())
