#!/usr/bin/env python3
"""Verify stage-runner shell scripts adhere to Neon's resumability and server rules."""
from __future__ import annotations

import argparse
import pathlib
import re
import sys


REQUIRED_PATTERNS: list[tuple[str, str]] = [
    ("STRICT_SHELL", r"set\s+-euo\s+pipefail"),
    ("UTC_TZ", r"TZ=UTC"),
    ("DONGLI_TMP", r"/data/dongli/tmp"),
    ("DONE_MARKER", r"\.done_"),
    ("TIMINGS_TSV", r"timings\.tsv"),
]

FORBIDDEN_PATTERNS: list[tuple[str, str]] = [
    ("SUDO_CALL", r"(?<![A-Za-z0-9_-])sudo\s+"),
    ("BARE_TMP", r"(?<![A-Za-z0-9_/-])/tmp(?:/|\b)"),
]


def check_runner_script(path: pathlib.Path) -> list[str]:
    """Return list of human-readable compliance issues for a stage-runner bash script."""
    text = path.read_text(encoding="utf-8")
    issues: list[str] = []
    for code, pattern in REQUIRED_PATTERNS:
        if not re.search(pattern, text):
            issues.append(f"{path}: missing required pattern {code} ({pattern})")
    for lineno, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        for code, pattern in FORBIDDEN_PATTERNS:
            if re.search(pattern, line):
                issues.append(f"{path}:{lineno}: forbidden pattern {code}")
    return issues


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint returning 0 if all runner scripts pass, 1 otherwise."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scripts", nargs="+", type=pathlib.Path, help="Bash runner scripts to check")
    args = parser.parse_args(argv)

    all_issues: list[str] = []
    for script in args.scripts:
        if not script.is_file():
            all_issues.append(f"{script}: file not found")
            continue
        all_issues.extend(check_runner_script(script))

    if all_issues:
        print("NEEDS_FIX")
        for item in all_issues:
            print(f"  - {item}")
        return 1
    print(f"ACCEPTED ({len(args.scripts)} runner script(s) verified)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
