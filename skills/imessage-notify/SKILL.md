---
name: imessage-notify
description: Global instant iMessage ping skill (`python3 ~/.gemini/skills/imessage-notify/scripts/imessage.py "content"`) using the stored recipient in `~/.gemini/config/imessage.env`; route via fast-path `Writer` (`Model="Gemini Helium (Low)"`).
---

# iMessage Notify Skill

## Quick Usage
Send a short completion or alert ping via fast-path `Writer` (`Model="Gemini Helium (Low)"`):

```bash
python3 ~/.gemini/skills/imessage-notify/scripts/imessage.py "content"
```

Options:
- `--dry-run`: validates config and prints `[dry-run] would send iMessage (N chars)` without invoking Messages.
- `--to HANDLE`: optional one-off recipient override (defaults to `IMESSAGE_TO` env var or `~/.gemini/config/imessage.env`).

## Sandbox & XPC Requirement
- Dry runs work inside the sandbox (`BypassSandbox: false`).
- Live sending invokes `osascript` -> macOS `Messages` XPC, which requires **`BypassSandbox: true`** when called from an agent tool (`run_command`).

## Strict Privacy & Security Rules
- **Generic notifications only:** Send only brief status/milestone pings (e.g., `"Dry run passed"`, `"Overnight wave finished"`). NEVER include company targets, protein sequences, mass-spec glycans, server IPs/hostnames, or internal file paths.
- **Zero PII leakage:** NEVER print, echo, log, or commit `~/.gemini/config/imessage.env` or the recipient phone number/handle into any repository file, report, or terminal output.
