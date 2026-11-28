---
name: deepseek-api
description: >-
  Call the DeepSeek API (defaulting to deepseek-flash / DeepSeek-V4.1-Flash-1017,
  or deepseek-v4-pro) from any project using the globally stored key in
  ~/.gemini/config/deepseek.env. Use for bulk screening, fast structured
  extraction, or delegation when the user asks to use DeepSeek.
---

# DeepSeek API Global Skill

Globally wired DeepSeek client (pure Python 3 stdlib, no pip dependencies).

## Key location
- Stored outside git repos at `~/.gemini/config/deepseek.env` (`chmod 600`, `DEEPSEEK_API_KEY=...`).
- Never print, echo, or commit the key.

## Models (`https://api.deepseek.com/v1/chat/completions`)
- `deepseek-flash` (default) — served by `DeepSeek-V4.1-Flash-1017` (fast, multimodal/vision-capable).
- `deepseek-v4-pro` — served by `DeepSeek-V4-Pro-0813` (flagship; check project rules before using on science tasks).

## Usage
```bash
# Test connection and verify served model ID:
python3 ~/.gemini/skills/deepseek-api/scripts/deepseek_call.py --test

# Run a prompt with attached context files:
python3 ~/.gemini/skills/deepseek-api/scripts/deepseek_call.py \
  --model deepseek-flash \
  --temperature 0 \
  --json \
  -c path/to/paper.txt \
  --prompt "Extract JSON fields ..."
```

Note: Requires network access (run with `BypassSandbox: true` if sandbox blocks outbound HTTPS). Usage metadata is printed to stderr as `[deepseek_usage] {...}`.
