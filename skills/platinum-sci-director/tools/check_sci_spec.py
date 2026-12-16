#!/usr/bin/env python3
"""Verify scientific specification Markdown files contain Platinum's required sections."""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys


REQUIRED_SPEC_SECTIONS: tuple[tuple[str, str, re.Pattern[str]], ...] = (
    (
        "MISSING_HYPOTHESIS",
        "hypothesis section",
        re.compile(r"^#{1,6}\s+.*hypothesis", re.IGNORECASE | re.MULTILINE),
    ),
    (
        "MISSING_HARD_GATES",
        "hard_gates section",
        re.compile(r"^#{1,6}\s+.*hard[_ -]?gates?", re.IGNORECASE | re.MULTILINE),
    ),
    (
        "MISSING_NEGATIVE_CONTROLS",
        "negative_controls section",
        re.compile(r"^#{1,6}\s+.*negative[_ -]?controls?", re.IGNORECASE | re.MULTILINE),
    ),
    (
        "MISSING_DRY_RUN",
        "dry_run section",
        re.compile(r"^#{1,6}\s+.*dry[_ -]?run", re.IGNORECASE | re.MULTILINE),
    ),
)


def check_spec_file(path: pathlib.Path) -> list[str]:
    """Validate that a scientific spec Markdown file exists and defines all required sections."""
    if not path.is_file():
        return [f"{path}: [FILE_NOT_FOUND] specification file does not exist"]
    text = path.read_text(encoding="utf-8")
    if not text.strip():
        return [f"{path}: [EMPTY_FILE] specification file is empty"]

    issues: list[str] = []
    for code, label, pattern in REQUIRED_SPEC_SECTIONS:
        if not pattern.search(text):
            issues.append(f"{path}: [{code}] missing required {label}")
    return issues


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint returning 0 (ACCEPTED) when all specs pass, or 1 (NEEDS_FIX)."""
    parser = argparse.ArgumentParser(
        prog="check_sci_spec.py",
        description=__doc__,
    )
    parser.add_argument(
        "specs",
        nargs="+",
        type=pathlib.Path,
        help="Scientific specification Markdown (.md) file(s) to validate",
    )
    parser.add_argument("--json", action="store_true", help="Emit JSON summary to stdout")
    args = parser.parse_args(argv)

    all_issues: list[str] = []
    for spec_path in args.specs:
        all_issues.extend(check_spec_file(spec_path))

    verdict = "ACCEPTED" if not all_issues else "NEEDS_FIX"
    if args.json:
        print(
            json.dumps(
                {
                    "verdict": verdict,
                    "checked_files": len(args.specs),
                    "issue_count": len(all_issues),
                    "issues": all_issues,
                },
                indent=2,
            )
        )
    elif all_issues:
        print("NEEDS_FIX")
        for issue in all_issues:
            print(f"  - {issue}")
    else:
        print(f"ACCEPTED ({len(args.specs)} scientific spec(s) verified)")

    return 0 if verdict == "ACCEPTED" else 1


if __name__ == "__main__":
    sys.exit(main())
