---
name: vmlinux-ring
description: Global instant desktop notification + audible PipeWire ring on `df-vmlinux` (`python3 ~/.gemini/skills/vmlinux-ring/scripts/vmlinux_ring.py "content"`), replacing retired iMessage permanently (`2026-12-28`). Route via fast-path `Writer` (`Model="Gemini Helium (Low)"`).
---

# vmlinux Ring Skill

Replaces `imessage-notify` permanently (`2026-12-28`: **iMessage is retired forever**). Plays an audible chime over PipeWire and shows a desktop `notify-send` alert on `df-vmlinux`.

## Command
```bash
python3 ~/.gemini/skills/vmlinux-ring/scripts/vmlinux_ring.py "content"
```

## Common Flags
- `--host HOST`: SSH target alias (default: `VMLINUX_RING_HOST` env var or `df-vmlinux`; pass `local` to run directly on the current Linux host).
- `--title TITLE`: desktop notification title (default: `AGY`).
- `--tone {single,double,triple,alarm}`: chime pattern (default: `double` using `/usr/share/sounds/freedesktop/stereo/complete.oga`).
- `--loud`: shorthand for `--tone triple`.
- `--urgency {low,normal,critical}`: `notify-send` urgency level (default: `critical`).
- `--sound PATH`: custom `.oga`/`.ogg`/`.wav` sound file path on the target host.
- `--no-sound`: desktop notification only.
- `--no-notify`: audible chime only.
- `--dry-run`: validate arguments and print the command plan without ringing or SSHing.
- `--timeout SEC`: SSH/command timeout in seconds (default: `20`).

## Behavior & Rules
- Uses `XDG_RUNTIME_DIR="/run/user/$(id -u)"`, `DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/$(id -u)/bus"`, and `DISPLAY="${DISPLAY:-:0}"` automatically on `df-vmlinux`.
- Audio player fallback order: `pw-play` -> `paplay` -> `canberra-gtk-play` -> `aplay`.
- Route quick user pings via fast-path `Writer` (`Model="Gemini Helium (Low)"`).
- Keep alerts brief (`<= 140` chars recommended); never include secrets or tokens.
