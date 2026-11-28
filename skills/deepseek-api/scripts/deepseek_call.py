#!/usr/bin/env python3
"""
Global DeepSeek API helper for Antigravity (AGY).
Pure Python 3 stdlib (zero dependencies). Reads DEEPSEEK_API_KEY from
environment or ~/.gemini/config/deepseek.env.
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

API_URL = "https://api.deepseek.com/v1/chat/completions"
ENV_PATH = Path.home() / ".gemini/config/deepseek.env"


def load_api_key() -> str:
    key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    if key:
        return key
    if ENV_PATH.exists():
        for line in ENV_PATH.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("DEEPSEEK_API_KEY="):
                val = line.split("=", 1)[1].strip().strip('"').strip("'")
                if val:
                    return val
    return ""


def call_deepseek(
    prompt: str,
    model: str = "deepseek-flash",
    system: str = "",
    context_files: list = None,
    temperature: float = 0.0,
    max_tokens: int = 4096,
    json_mode: bool = False,
    timeout: int = 120,
) -> dict:
    api_key = load_api_key()
    if not api_key:
        raise RuntimeError(f"DEEPSEEK_API_KEY not set in env or {ENV_PATH}")

    parts = []
    for cf in (context_files or []):
        p = Path(cf)
        text = p.read_text(encoding="utf-8", errors="replace")
        parts.append(f"=== FILE: {p.name} ===\n{text}")
    if prompt:
        parts.append(prompt)
    user_content = "\n\n".join(parts)

    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": user_content})

    payload = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}

    req = urllib.request.Request(
        API_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def main():
    ap = argparse.ArgumentParser(description="Call DeepSeek API (default: deepseek-flash)")
    ap.add_argument("--model", default="deepseek-flash", help="Model ID (default: deepseek-flash)")
    ap.add_argument("--system", default="", help="Optional system prompt")
    ap.add_argument("-c", "--context", action="append", default=[], help="Context file(s) to prepend")
    ap.add_argument("--prompt", default="", help="User prompt (or pipe via stdin)")
    ap.add_argument("--temperature", type=float, default=0.0)
    ap.add_argument("--max-tokens", type=int, default=4096)
    ap.add_argument("--json", action="store_true", help="Request JSON object output")
    ap.add_argument("--test", action="store_true", help="Quick connectivity and model check")
    args = ap.parse_args()

    prompt = "Reply with OK only." if args.test else args.prompt
    if not prompt and not sys.stdin.isatty():
        prompt = sys.stdin.read()
    if not prompt and not args.context:
        ap.error("Provide --prompt, stdin, -c context file, or --test")

    try:
        data = call_deepseek(
            prompt=prompt,
            model=args.model,
            system=args.system,
            context_files=args.context,
            temperature=args.temperature,
            max_tokens=32 if args.test else args.max_tokens,
            json_mode=args.json and not args.test,
        )
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        print(f"HTTP {e.code}: {body}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)

    content = data["choices"][0]["message"]["content"]
    usage = data.get("usage") or {}
    trailer = {
        "requested_model": args.model,
        "served_model": data.get("model"),
        "prompt_tokens": usage.get("prompt_tokens"),
        "completion_tokens": usage.get("completion_tokens"),
        "total_tokens": usage.get("total_tokens"),
    }
    print(content)
    print(f"[deepseek_usage] {json.dumps(trailer)}", file=sys.stderr)


if __name__ == "__main__":
    main()
