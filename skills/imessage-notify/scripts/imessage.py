#!/usr/bin/env python3
"""Send a brief iMessage ping via macOS Messages without exposing recipient PII."""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

ENV_PATH = Path.home() / ".gemini" / "config" / "imessage.env"

APPLESCRIPT = """on run argv
  set targetBuddy to item 1 of argv
  set msgText to item 2 of argv
  tell application "Messages" to send msgText to buddy targetBuddy of (1st account whose service type = iMessage)
end run"""


def _read_env_handle(path: Path) -> str:
    if not path.exists():
        return ""
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        if key.strip() == "IMESSAGE_TO":
            return val.strip().strip('"').strip("'")
    return ""


def _resolve_handle(cli_to: str | None) -> str:
    if cli_to and cli_to.strip():
        return cli_to.strip()
    env_val = os.environ.get("IMESSAGE_TO", "").strip()
    if env_val:
        return env_val
    return _read_env_handle(ENV_PATH)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Send a short iMessage notification.")
    parser.add_argument("message", nargs="+", help="Message words (joined by space)")
    parser.add_argument("--to", dest="to_handle", default=None, help="Optional recipient override")
    parser.add_argument("--dry-run", action="store_true", help="Validate config without sending")
    args = parser.parse_args(argv)

    msg = " ".join(args.message).strip()
    if not msg:
        print("Error: empty message.", file=sys.stderr)
        return 1

    to_handle = _resolve_handle(args.to_handle)
    if not to_handle:
        print(f"Error: recipient missing (set IMESSAGE_TO or {ENV_PATH}).", file=sys.stderr)
        return 1

    if args.dry_run:
        print(f"[dry-run] would send iMessage ({len(msg)} chars)")
        return 0

    subprocess.run(["osascript", "-e", APPLESCRIPT, to_handle, msg], check=True)
    print("iMessage sent.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
