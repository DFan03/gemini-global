#!/usr/bin/env python3
"""Verify tool dossier Markdown files satisfy CLAUDE.md Rule 6 (Silicon dossier schema)."""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys


MARKDOWN_TABLE_RE: re.Pattern[str] = re.compile(r"^\|.+\|.+\|", re.MULTILINE)
SOURCE_FILE_LINE_RE: re.Pattern[str] = re.compile(
    r"(?:"
    r"file:line"
    r"|[A-Za-z0-9_./-]+\.(?:py|rs|yaml|yml|toml|sh|md|json|cpp|cu|c|h)(?::~?\d+|\s+l\.\d+)"
    r"|(?<=[\s|`]):\d+"
    r")",
    re.IGNORECASE,
)
PAPER_WORKFLOW_RE: re.Pattern[str] = re.compile(
    r"^#{1,6}\s+.*\bpaper\b.*(?:workflow|level)",
    re.IGNORECASE | re.MULTILINE,
)
LICENCE_RE: re.Pattern[str] = re.compile(r"\blicen[cs]e\b", re.IGNORECASE)
OPEN_QUESTIONS_RE: re.Pattern[str] = re.compile(
    r"(?:^#{1,6}\s+.*open\s+questions|\*\*open\s+questions)",
    re.IGNORECASE | re.MULTILINE,
)


def check_dossier_file(path: pathlib.Path) -> list[str]:
    """Check CLI/file:line table, paper workflow, licence check, and open questions."""
    if not path.is_file():
        return [f"{path}: [FILE_NOT_FOUND] dossier file does not exist"]
    text = path.read_text(encoding="utf-8")
    if not text.strip():
        return [f"{path}: [EMPTY_FILE] dossier file is empty"]

    issues: list[str] = []
    if not (MARKDOWN_TABLE_RE.search(text) and SOURCE_FILE_LINE_RE.search(text)):
        issues.append(
            f"{path}: [MISSING_CLI_SOURCE_TABLE] missing CLI/config option table with file:line citations"
        )
    if not PAPER_WORKFLOW_RE.search(text):
        issues.append(
            f"{path}: [MISSING_PAPER_WORKFLOW] missing paper-level workflow section"
        )
    if not LICENCE_RE.search(text):
        issues.append(
            f"{path}: [MISSING_LICENCE_CHECK] missing source/weights licence check"
        )
    if not OPEN_QUESTIONS_RE.search(text):
        issues.append(
            f"{path}: [MISSING_OPEN_QUESTIONS] missing open questions for human check"
        )
    return issues


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint returning 0 (ACCEPTED) when all dossiers pass, or 1 (NEEDS_FIX)."""
    parser = argparse.ArgumentParser(
        prog="check_dossier.py",
        description=__doc__,
    )
    parser.add_argument(
        "dossiers",
        nargs="+",
        type=pathlib.Path,
        help="Tool dossier Markdown (.md) file(s) to validate",
    )
    parser.add_argument("--json", action="store_true", help="Emit JSON summary to stdout")
    args = parser.parse_args(argv)

    all_issues: list[str] = []
    for dossier_path in args.dossiers:
        all_issues.extend(check_dossier_file(dossier_path))

    verdict = "ACCEPTED" if not all_issues else "NEEDS_FIX"
    if args.json:
        print(
            json.dumps(
                {
                    "verdict": verdict,
                    "checked_files": len(args.dossiers),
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
        print(f"ACCEPTED ({len(args.dossiers)} tool dossier(s) verified)")

    return 0 if verdict == "ACCEPTED" else 1


if __name__ == "__main__":
    sys.exit(main())
