#!/usr/bin/env python3
"""Trigger an audible PipeWire chime + desktop notification on df-vmlinux."""
from __future__ import annotations

import argparse
import os
import shlex
import socket
import subprocess
import sys

DEFAULT_HOST = "df-vmlinux"
COMPLETE_SOUND = "/usr/share/sounds/freedesktop/stereo/complete.oga"
ALARM_SOUND = "/usr/share/sounds/freedesktop/stereo/alarm-clock-elapsed.oga"


def build_remote_cmd(
    *,
    title: str,
    body: str,
    tone: str,
    urgency: str,
    sound_path: str | None,
    no_sound: bool,
    no_notify: bool,
) -> str:
    """Build a self-contained shell snippet for df-vmlinux PipeWire + notify-send."""
    parts: list[str] = [
        'UID_NUM="$(id -u)"',
        'export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$UID_NUM}"',
        'export DBUS_SESSION_BUS_ADDRESS="${DBUS_SESSION_BUS_ADDRESS:-unix:path=$XDG_RUNTIME_DIR/bus}"',
        'export DISPLAY="${DISPLAY:-:0}"',
    ]

    if not no_sound:
        chosen_sound = sound_path or (ALARM_SOUND if tone == "alarm" else COMPLETE_SOUND)
        q_sound = shlex.quote(chosen_sound)
        play_once = (
            f'if command -v pw-play >/dev/null 2>&1; then pw-play {q_sound}; '
            f'elif command -v paplay >/dev/null 2>&1; then paplay {q_sound}; '
            f'elif command -v canberra-gtk-play >/dev/null 2>&1; then canberra-gtk-play -f {q_sound}; '
            f'elif command -v aplay >/dev/null 2>&1; then aplay -q {q_sound}; '
            f'else echo "NO_AUDIO_PLAYER" >&2; exit 127; fi'
        )
        if tone == "single":
            sound_seq = f"({play_once})"
        elif tone == "triple":
            sound_seq = f"({play_once}) && sleep 0.2 && ({play_once}) && sleep 0.2 && ({play_once})"
        elif tone == "alarm":
            sound_seq = f"({play_once}) && sleep 0.25 && ({play_once})"
        else:  # double (matches it-ops active_mirror_sync.py)
            sound_seq = f"({play_once}) && sleep 0.25 && ({play_once})"
        parts.append(sound_seq)

    if not no_notify:
        q_title = shlex.quote(title)
        q_body = shlex.quote(body)
        q_urg = shlex.quote(urgency)
        parts.append(
            f"(command -v notify-send >/dev/null 2>&1 && "
            f"notify-send -u {q_urg} {q_title} {q_body} >/dev/null 2>&1 || true)"
        )

    return " && ".join(parts)


def is_local_target(host: str) -> bool:
    if host in ("local", "localhost", "127.0.0.1"):
        return True
    short = socket.gethostname().split(".")[0]
    return host == short or host == socket.gethostname()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Send an audible PipeWire chime + desktop notification to df-vmlinux."
    )
    parser.add_argument("message", nargs="+", help="Alert message text.")
    parser.add_argument(
        "--host",
        default=os.environ.get("VMLINUX_RING_HOST", DEFAULT_HOST).strip() or DEFAULT_HOST,
        help=f"SSH host alias (default: {DEFAULT_HOST} or $VMLINUX_RING_HOST).",
    )
    parser.add_argument("--title", default="AGY", help="Desktop notification title (default: AGY).")
    parser.add_argument(
        "--tone",
        choices=("single", "double", "triple", "alarm"),
        default="double",
        help="Chime pattern (default: double).",
    )
    parser.add_argument("--loud", action="store_true", help="Alias for --tone triple.")
    parser.add_argument(
        "--urgency",
        choices=("low", "normal", "critical"),
        default="critical",
        help="notify-send urgency (default: critical).",
    )
    parser.add_argument("--sound", default=None, help="Override sound file path on target host.")
    parser.add_argument("--no-sound", action="store_true", help="Desktop notification only.")
    parser.add_argument("--no-notify", action="store_true", help="Audible chime only.")
    parser.add_argument("--timeout", type=int, default=20, help="Timeout in seconds (default: 20).")
    parser.add_argument("--dry-run", action="store_true", help="Print plan without ringing.")
    args = parser.parse_args(argv)

    body = " ".join(args.message).strip()
    if not body:
        print("Error: message cannot be empty.", file=sys.stderr)
        return 2
    if args.no_sound and args.no_notify:
        print("Error: cannot pass both --no-sound and --no-notify.", file=sys.stderr)
        return 2

    tone = "triple" if args.loud else args.tone
    remote_cmd = build_remote_cmd(
        title=args.title,
        body=body,
        tone=tone,
        urgency=args.urgency,
        sound_path=args.sound,
        no_sound=args.no_sound,
        no_notify=args.no_notify,
    )

    if args.dry_run:
        mode = "local" if is_local_target(args.host) else f"ssh:{args.host}"
        print(
            f"[dry-run] would ring {mode} (tone={tone}, urgency={args.urgency}, "
            f"sound={not args.no_sound}, notify={not args.no_notify}, {len(body)} chars)"
        )
        return 0

    if is_local_target(args.host):
        cmd = ["bash", "-lc", remote_cmd]
    else:
        cmd = [
            "ssh",
            "-o", "BatchMode=yes",
            "-o", "ConnectTimeout=8",
            args.host,
            remote_cmd,
        ]

    res = subprocess.run(cmd, capture_output=True, text=True, timeout=args.timeout)
    if res.returncode != 0:
        err = (res.stderr or res.stdout).strip()
        print(f"Error: vmlinux ring failed on {args.host} (rc={res.returncode}): {err}", file=sys.stderr)
        return res.returncode

    print(f"vmlinux ring sent to {args.host}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
