#!/usr/bin/env python3
"""Audit docs/HANDOFF.md for scannability: size of the LIVE state, UTC, next steps.

Replaces the previous "<= 80 lines" rule (2026-11-30). That rule had no PI decision
behind it, was never wired into anything, and measured the wrong thing: this file's
lines are dense, so 88 lines is 37 KB while 80 short lines could be 6 KB. What a
taking-over agent actually needs is for the *live* state to be small enough to read
before acting, with finished work still available below.

So this tool measures bytes above the "## Archive" heading and prints a per-section
breakdown, naming where the weight sits instead of only saying "too long".

Being over target is a prompt to move a finished block into the Archive (or out to
its own dated report, leaving a pointer) -- never to delete science.

Usage:
    python3 ~/.gemini/skills/hydrogen-documentator/tools/check_handoff_budget.py docs/HANDOFF.md
    python3 ~/.gemini/skills/hydrogen-documentator/tools/check_handoff_budget.py docs/HANDOFF.md --target-kb 20
"""

from __future__ import annotations

import argparse
import pathlib
import re
import sys

ARCHIVE_RE = re.compile(r"^## Archive\b", re.M)
DEFAULT_TARGET_KB = 20.0


def split_live(text: str) -> tuple[str, str]:
    """Return (live, archive). Everything from the '## Archive' heading on is archive."""
    m = ARCHIVE_RE.search(text)
    return (text, "") if not m else (text[:m.start()], text[m.start():])


def section_sizes(live: str) -> list[tuple[str, int]]:
    """Bytes per '##' section of the live part, largest first."""
    parts = re.split(r"^(## .*)$", live, flags=re.M)
    out: list[tuple[str, int]] = []
    if parts and parts[0].strip():
        out.append(("(header)", len(parts[0].encode())))
    for i in range(1, len(parts) - 1, 2):
        title = parts[i].lstrip("# ").strip()
        out.append((title[:58], len(parts[i].encode()) + len(parts[i + 1].encode())))
    return sorted(out, key=lambda kv: -kv[1])


def audit_handoff(path: pathlib.Path, target_kb: float = DEFAULT_TARGET_KB) -> tuple[list[str], list[str]]:
    """Return (issues, info_lines)."""
    if not path.is_file():
        return [f"{path}: file does not exist"], []

    text = path.read_text(encoding="utf-8")
    live, archive = split_live(text)
    live_kb, arch_kb = len(live.encode()) / 1024, len(archive.encode()) / 1024

    issues: list[str] = []
    info = [f"{path}: live {live_kb:.1f} KB (target <= {target_kb:.0f} KB), "
            f"archive {arch_kb:.1f} KB, {text.count(chr(10)) + 1} lines total"]

    if live_kb > target_kb:
        issues.append(f"{path}: live state {live_kb:.1f} KB exceeds the {target_kb:.0f} KB target "
                      f"-- move a FINISHED block below '## Archive', or out to its own dated report "
                      f"leaving a pointer. Never delete science to hit a number.")
    if not archive:
        info.append("note: no '## Archive' heading, so the whole file counts as live state")
    if "UTC" not in text:
        issues.append(f"{path}: missing explicit UTC timestamp marker")
    if "## Next steps" not in text and "## Next Steps" not in text:
        issues.append(f"{path}: missing '## Next steps' section")

    sizes = section_sizes(live)
    if sizes:
        info.append("heaviest live sections:")
        info += [f"    {kb/1024:6.1f} KB  {name}" for name, kb in sizes[:6]]
    return issues, info


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("path", nargs="?", default="docs/HANDOFF.md", type=pathlib.Path)
    ap.add_argument("--target-kb", type=float, default=DEFAULT_TARGET_KB,
                    help=f"live-state size target in KB (default {DEFAULT_TARGET_KB:.0f})")
    ap.add_argument("--max-lines", type=int, default=None,
                    help="deprecated and ignored; the 80-line rule was retired 2026-11-30")
    args = ap.parse_args()

    if args.max_lines is not None:
        print("note: --max-lines is ignored (the line-count rule was retired 2026-11-30)", file=sys.stderr)

    issues, info = audit_handoff(args.path, args.target_kb)
    for line in info:
        print(line)
    if issues:
        print("\nNEEDS_FIX")
        for i in issues:
            print(f"  - {i}")
        return 1
    print("\nACCEPTED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
