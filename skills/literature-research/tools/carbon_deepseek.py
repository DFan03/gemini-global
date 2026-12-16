#!/usr/bin/env python3
"""
Firewalled DeepSeek CLI wrapper for C · Carbon (~/.gemini/skills/literature-research/).

Wraps /Users/a000000/.gemini/skills/deepseek-api/scripts/deepseek_call.py using
pure Python 3 stdlib only, enforcing:
  1. Model gate: defaults to `deepseek-flash`; requires `--allow-pro` if
     `--model deepseek-v4-pro` (or any pro variant) is requested.
  2. Hard public-only firewall (`scan_for_company_data(text, paths)`) BEFORE any
     network call: blocks company MS paths/files (`ms_data_incoming`,
     `factorC/ms`, `/ms/`, `MS_STANDARD`, `.mzML`, `.raw`), Factor C identifiers
     (`P28175`, `Tachypleus`), and Factor C sequence signatures (`CTTNGT` or any
     >=25-aa contiguous substring of `reference/p28175.fasta`).
  3. `--dry-run`: validates model gate + firewall + inputs and prints safe JSON
     metadata without touching the network or printing API keys.
  4. `--batch-jsonl`: concurrent ThreadPoolExecutor pool (up to 64 workers) for
     public abstract triage / structured extraction with resumable JSONL output.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import importlib.util
import json
import os
from pathlib import Path
import re
import sys
import threading
from typing import Iterable, Sequence
import urllib.error

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_FASTA_PATH = REPO_ROOT / "reference" / "p28175.fasta"
GLOBAL_DEEPSEEK_SCRIPT = (
    Path.home() / ".gemini" / "skills" / "deepseek-api" / "scripts" / "deepseek_call.py"
)

DEFAULT_MODEL = "deepseek-flash"
PRO_MODEL = "deepseek-v4-pro"
ALLOWED_MODELS = {DEFAULT_MODEL, PRO_MODEL}
MAX_WORKERS_LIMIT = 64
MIN_SEQ_MATCH_LEN = 25


class FirewallViolationError(ValueError):
    """Raised when company-sensitive target/MS data or gated model use is detected."""

    def __init__(self, violations: Sequence[str]):
        self.violations = list(violations)
        super().__init__("; ".join(self.violations))


# Compiled regex guards for company target & server-only mass-spec artifacts.
_TEXT_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("ms_data_incoming", re.compile(r"ms_data_incoming", re.IGNORECASE)),
    ("factorC/ms", re.compile(r"factor\s*[_-]?\s*c[/\\]ms\b", re.IGNORECASE)),
    ("MS_STANDARD", re.compile(r"ms_standard", re.IGNORECASE)),
    (".mzML", re.compile(r"\.mzml\b", re.IGNORECASE)),
    (".raw", re.compile(r"\.raw(?=$|[\s'\",;:\])}>])", re.IGNORECASE)),
    ("P28175", re.compile(r"p28175", re.IGNORECASE)),
    ("Tachypleus", re.compile(r"tachypleus", re.IGNORECASE)),
    ("CTTNGT_signature", re.compile(r"cttngt", re.IGNORECASE)),
)

# Matches `/ms/` directory segments in inline text while avoiding `LC/MS/MS` or `GC/MS/MS`.
_INLINE_MS_PATH_RE = re.compile(r"(?:^|[\s'\"=:(]|[\w.-]+)[/\\]ms[/\\]", re.IGNORECASE)
_PUBLIC_MSMS_RE = re.compile(
    r"\b(?:LC|GC|CE|IMS|HPLC|UPLC|UHPLC|MALDI|ESI|TOF|QTOF)[/\\]MS[/\\]MS\b",
    re.IGNORECASE,
)


def _load_p28175_sequence(fasta_path: Path | None = None) -> str:
    candidates = []
    if fasta_path is not None:
        candidates.append(Path(fasta_path))
    candidates.append(DEFAULT_FASTA_PATH)
    cwd_fasta = Path.cwd() / "reference" / "p28175.fasta"
    if cwd_fasta not in candidates:
        candidates.append(cwd_fasta)

    for cand in candidates:
        if cand.is_file():
            lines = cand.read_text(encoding="utf-8", errors="replace").splitlines()
            seq = "".join(
                line.strip().upper()
                for line in lines
                if line.strip() and not line.lstrip().startswith(">")
            )
            seq = re.sub(r"[^A-Z]", "", seq)
            if len(seq) >= MIN_SEQ_MATCH_LEN:
                return seq
    return ""


def _build_kmers(seq: str, k: int = MIN_SEQ_MATCH_LEN) -> frozenset[str]:
    if len(seq) < k:
        return frozenset()
    return frozenset(seq[i : i + k] for i in range(len(seq) - k + 1))


def _has_ms_path_segment(raw_path: str) -> bool:
    norm = raw_path.replace("\\", "/")
    if re.search(r"(?:^|/)ms(?:/|$)", norm, flags=re.IGNORECASE):
        return True
    parts = [p.lower() for p in Path(norm).parts]
    return "ms" in parts or "ms_data_incoming" in parts


def _scan_single_text(
    label: str,
    content: str,
    kmer_set: frozenset[str],
) -> list[str]:
    violations: list[str] = []
    if not content:
        return violations

    for rule_name, pattern in _TEXT_PATTERNS:
        if pattern.search(content):
            violations.append(f"{label}: matched forbidden pattern `{rule_name}`")

    scrubbed_msms = _PUBLIC_MSMS_RE.sub("", content)
    if _INLINE_MS_PATH_RE.search(scrubbed_msms):
        violations.append(f"{label}: matched forbidden `/ms/` path reference")

    if kmer_set:
        letters_only = re.sub(r"[^A-Za-z]", "", content).upper()
        if len(letters_only) >= MIN_SEQ_MATCH_LEN:
            for idx in range(len(letters_only) - MIN_SEQ_MATCH_LEN + 1):
                if letters_only[idx : idx + MIN_SEQ_MATCH_LEN] in kmer_set:
                    violations.append(
                        f"{label}: contains >={MIN_SEQ_MATCH_LEN}-aa Factor C (P28175) sequence substring"
                    )
                    break

    return violations


def scan_for_company_data(
    text: str = "",
    paths: Sequence[str | Path] | None = None,
    *,
    fasta_path: Path | None = None,
    raise_on_violation: bool = True,
) -> list[str]:
    """
    Scan prompt text and all context file paths + contents for company-sensitive
    Factor C / mass-spec identifiers or >=25-aa P28175 sequence substrings.

    Raises FirewallViolationError by default if any violation is detected.
    """
    kmer_set = _build_kmers(_load_p28175_sequence(fasta_path))
    violations: list[str] = []

    if text:
        violations.extend(_scan_single_text("prompt_text", text, kmer_set))

    for item in paths or []:
        raw_str = str(item)
        p = Path(item)
        if _has_ms_path_segment(raw_str):
            violations.append(f"path `{raw_str}`: references forbidden `/ms/` directory")
        violations.extend(_scan_single_text(f"path `{raw_str}`", raw_str, kmer_set))

        if p.exists() and p.is_file():
            file_text = p.read_text(encoding="utf-8", errors="replace")
            violations.extend(
                _scan_single_text(f"file_content `{p.name}`", file_text, kmer_set)
            )

    if violations and raise_on_violation:
        raise FirewallViolationError(violations)
    return violations


def validate_model_choice(model: str, allow_pro: bool = False) -> None:
    """Enforce default `deepseek-flash` and explicit `--allow-pro` gate on `deepseek-v4-pro`."""
    normalized = (model or "").strip()
    if normalized == PRO_MODEL or "pro" in normalized.lower():
        if normalized != PRO_MODEL:
            raise FirewallViolationError(
                [f"Unsupported pro model alias `{normalized}`; use `{PRO_MODEL}` with `--allow-pro`."]
            )
        if not allow_pro:
            raise FirewallViolationError(
                [
                    f"Model `{PRO_MODEL}` is gated by project rule; pass `--allow-pro` only with explicit sign-off."
                ]
            )
        return
    if normalized not in ALLOWED_MODELS:
        raise FirewallViolationError(
            [f"Unsupported model `{normalized}`; allowed models: {sorted(ALLOWED_MODELS)}"]
        )


def _load_global_deepseek_module(script_path: Path = GLOBAL_DEEPSEEK_SCRIPT):
    if not script_path.is_file():
        raise FileNotFoundError(f"Global DeepSeek helper not found at {script_path}")
    spec = importlib.util.spec_from_file_location("_agy_deepseek_call", str(script_path))
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load module spec from {script_path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _redact_secrets(message: str, extra_secrets: Iterable[str] = ()) -> str:
    if not message:
        return message
    out = message
    env_key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    secrets = [s for s in [env_key, *extra_secrets] if s and len(s) >= 6]
    for sec in secrets:
        out = out.replace(sec, "[REDACTED_KEY]")
    out = re.sub(r"Bearer\s+[A-Za-z0-9._\-]+", "Bearer [REDACTED_KEY]", out)
    out = re.sub(r"sk-[A-Za-z0-9._\-]{8,}", "[REDACTED_KEY]", out)
    return out


def _read_completed_ids(out_jsonl: Path) -> set[str]:
    done: set[str] = set()
    if not out_jsonl.is_file():
        return done
    for line in out_jsonl.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if obj.get("status") == "ok" and obj.get("id") is not None:
            done.add(str(obj["id"]))
    return done


def _parse_batch_records(
    batch_path: Path,
    default_prompt: str,
    default_system: str,
) -> list[dict]:
    if not batch_path.is_file():
        raise FileNotFoundError(f"Batch JSONL file not found: {batch_path}")

    records: list[dict] = []
    raw_lines = batch_path.read_text(encoding="utf-8", errors="replace").splitlines()
    for idx, raw in enumerate(raw_lines, start=1):
        stripped = raw.strip()
        if not stripped:
            continue
        obj = json.loads(stripped)
        rec_id = str(obj.get("id") or obj.get("doi") or obj.get("pmid") or f"row_{idx}")
        rec_prompt = str(obj.get("prompt") or "")
        rec_text = str(obj.get("text") or obj.get("abstract") or "")
        if default_prompt and rec_text and not rec_prompt:
            combined_prompt = f"{default_prompt}\n\n{rec_text}"
        elif default_prompt and rec_prompt:
            combined_prompt = f"{default_prompt}\n\n{rec_prompt}"
        else:
            combined_prompt = rec_prompt or rec_text
        rec_system = str(obj.get("system") or default_system or "")
        rec_contexts = list(obj.get("context_files") or [])
        records.append(
            {
                "id": rec_id,
                "prompt": combined_prompt,
                "system": rec_system,
                "context_files": rec_contexts,
            }
        )
    return records


def run_batch_jsonl(
    *,
    batch_path: Path,
    out_path: Path,
    model: str,
    default_prompt: str,
    default_system: str,
    temperature: float,
    max_tokens: int,
    json_mode: bool,
    workers: int,
    timeout: int,
    dry_run: bool,
    fasta_path: Path | None = None,
) -> dict:
    # 1. Pre-flight firewall scan across batch path and EVERY record before any network call.
    scan_for_company_data("", [batch_path, out_path], fasta_path=fasta_path)
    records = _parse_batch_records(batch_path, default_prompt, default_system)
    for rec in records:
        scan_for_company_data(
            f"{rec['system']}\n{rec['prompt']}",
            rec["context_files"],
            fasta_path=fasta_path,
        )

    completed_ids = _read_completed_ids(out_path)
    pending = [r for r in records if r["id"] not in completed_ids]
    bounded_workers = max(1, min(int(workers), MAX_WORKERS_LIMIT))

    if dry_run:
        return {
            "mode": "batch_dry_run",
            "firewall": "PASS",
            "model": model,
            "json_mode": bool(json_mode),
            "workers": bounded_workers,
            "batch_jsonl": str(batch_path),
            "out_jsonl": str(out_path),
            "total_records": len(records),
            "already_completed": len(completed_ids),
            "pending_records": len(pending),
        }

    ds_mod = _load_global_deepseek_module()
    loaded_key = ds_mod.load_api_key()
    if not loaded_key:
        raise RuntimeError("DEEPSEEK_API_KEY is not configured in environment or ~/.gemini/config/deepseek.env")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    write_lock = threading.Lock()
    ok_count = 0
    err_count = 0

    def _worker(rec: dict) -> dict:
        try:
            resp = ds_mod.call_deepseek(
                prompt=rec["prompt"],
                model=model,
                system=rec["system"],
                context_files=rec["context_files"],
                temperature=temperature,
                max_tokens=max_tokens,
                json_mode=json_mode,
                timeout=timeout,
            )
            content = resp["choices"][0]["message"]["content"]
            usage = resp.get("usage") or {}
            return {
                "id": rec["id"],
                "status": "ok",
                "served_model": resp.get("model"),
                "content": content,
                "usage": {
                    "prompt_tokens": usage.get("prompt_tokens"),
                    "completion_tokens": usage.get("completion_tokens"),
                    "total_tokens": usage.get("total_tokens"),
                },
            }
        except Exception as exc:  # pragma: no cover - network runtime path
            return {
                "id": rec["id"],
                "status": "error",
                "error": _redact_secrets(str(exc), [loaded_key]),
            }

    with out_path.open("a", encoding="utf-8") as fout:
        with ThreadPoolExecutor(max_workers=bounded_workers) as pool:
            fut_map = {pool.submit(_worker, rec): rec["id"] for rec in pending}
            for fut in as_completed(fut_map):
                row = fut.result()
                with write_lock:
                    fout.write(json.dumps(row, ensure_ascii=False) + "\n")
                    fout.flush()
                if row["status"] == "ok":
                    ok_count += 1
                else:
                    err_count += 1

    return {
        "mode": "batch_run",
        "firewall": "PASS",
        "model": model,
        "workers": bounded_workers,
        "total_records": len(records),
        "skipped_completed": len(completed_ids),
        "succeeded": ok_count,
        "failed": err_count,
        "out_jsonl": str(out_path),
    }


def build_arg_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        description="Carbon firewalled DeepSeek CLI (public literature ONLY; blocks Factor C & MS data)."
    )
    ap.add_argument(
        "--model",
        default=DEFAULT_MODEL,
        help=f"Model ID (default: {DEFAULT_MODEL}; `{PRO_MODEL}` requires --allow-pro)",
    )
    ap.add_argument(
        "--allow-pro",
        action="store_true",
        help=f"Explicit gate flag required when requesting `--model {PRO_MODEL}`",
    )
    ap.add_argument("--system", default="", help="Optional system prompt (scanned by firewall)")
    ap.add_argument(
        "-c",
        "--context",
        action="append",
        default=[],
        help="Public context file(s) to prepend (paths & contents scanned by firewall)",
    )
    ap.add_argument("--prompt", default="", help="Public user prompt (or pipe via stdin)")
    ap.add_argument("--temperature", type=float, default=0.0)
    ap.add_argument("--max-tokens", type=int, default=4096)
    ap.add_argument("--timeout", type=int, default=120)
    ap.add_argument("--json", action="store_true", help="Request JSON object output")
    ap.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate model gate + firewall and print safe metadata without calling network",
    )
    ap.add_argument(
        "--batch-jsonl",
        default="",
        help="Input JSONL file for concurrent abstract triage / extraction",
    )
    ap.add_argument(
        "--out-jsonl",
        default="",
        help="Resumable output JSONL file path (required with --batch-jsonl)",
    )
    ap.add_argument(
        "--workers",
        type=int,
        default=16,
        help=f"Concurrent worker count for --batch-jsonl (1..{MAX_WORKERS_LIMIT}, default: 16)",
    )
    return ap


def main(argv: Sequence[str] | None = None) -> int:
    ap = build_arg_parser()
    args = ap.parse_args(argv)

    if args.workers < 1 or args.workers > MAX_WORKERS_LIMIT:
        print(
            f"[CONFIG_ERROR] --workers must be between 1 and {MAX_WORKERS_LIMIT} (got {args.workers})",
            file=sys.stderr,
        )
        return 2

    # Gate 1: Enforce model choice (`deepseek-flash` default; `deepseek-v4-pro` requires `--allow-pro`).
    try:
        validate_model_choice(args.model, allow_pro=args.allow_pro)
    except FirewallViolationError as exc:
        print(f"[MODEL_GATE_BLOCKED] {_redact_secrets(str(exc))}", file=sys.stderr)
        return 2

    # Batch JSONL mode.
    if args.batch_jsonl:
        if not args.out_jsonl:
            print("[CONFIG_ERROR] --out-jsonl is required when --batch-jsonl is set", file=sys.stderr)
            return 2
        try:
            summary = run_batch_jsonl(
                batch_path=Path(args.batch_jsonl),
                out_path=Path(args.out_jsonl),
                model=args.model,
                default_prompt=args.prompt,
                default_system=args.system,
                temperature=args.temperature,
                max_tokens=args.max_tokens,
                json_mode=args.json,
                workers=args.workers,
                timeout=args.timeout,
                dry_run=args.dry_run,
            )
        except FirewallViolationError as exc:
            print(f"[FIREWALL_BLOCKED] {_redact_secrets(str(exc))}", file=sys.stderr)
            return 3
        except Exception as exc:
            print(f"[BATCH_ERROR] {_redact_secrets(str(exc))}", file=sys.stderr)
            return 1

        print(json.dumps(summary, indent=2))
        return 0 if summary.get("failed", 0) == 0 else 1

    # Single-call mode.
    prompt = args.prompt
    if not prompt and argv is None and not sys.stdin.isatty():
        prompt = sys.stdin.read()

    if not prompt and not args.context:
        ap.error("Provide --prompt, stdin, -c context file, or --batch-jsonl")

    # Confirm all -c context files exist before firewall scan so missing files fail clearly.
    for ctx in args.context:
        if not Path(ctx).is_file():
            try:
                scan_for_company_data(f"{args.system}\n{prompt}", args.context)
            except FirewallViolationError as exc:
                print(f"[FIREWALL_BLOCKED] {_redact_secrets(str(exc))}", file=sys.stderr)
                return 3
            print(f"[INPUT_ERROR] Context file not found: {ctx}", file=sys.stderr)
            return 2

    # Gate 2: Hard public-only firewall scan BEFORE any network or key access.
    try:
        scan_for_company_data(f"{args.system}\n{prompt}", args.context)
    except FirewallViolationError as exc:
        print(f"[FIREWALL_BLOCKED] {_redact_secrets(str(exc))}", file=sys.stderr)
        return 3

    if args.dry_run:
        meta = {
            "mode": "single_dry_run",
            "firewall": "PASS",
            "model": args.model,
            "allow_pro": bool(args.allow_pro),
            "json_mode": bool(args.json),
            "temperature": args.temperature,
            "max_tokens": args.max_tokens,
            "prompt_chars": len(prompt),
            "system_chars": len(args.system),
            "context_files": [str(Path(c)) for c in args.context],
            "helper_script": str(GLOBAL_DEEPSEEK_SCRIPT),
        }
        print(json.dumps(meta, indent=2))
        return 0

    # Live call delegated to global deepseek_call.py (never printing keys).
    loaded_key = ""
    try:
        ds_mod = _load_global_deepseek_module()
        loaded_key = ds_mod.load_api_key()
        data = ds_mod.call_deepseek(
            prompt=prompt,
            model=args.model,
            system=args.system,
            context_files=args.context,
            temperature=args.temperature,
            max_tokens=args.max_tokens,
            json_mode=args.json,
            timeout=args.timeout,
        )
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        print(
            f"HTTP {exc.code}: {_redact_secrets(body, [loaded_key])}",
            file=sys.stderr,
        )
        return 1
    except Exception as exc:
        print(f"ERROR: {_redact_secrets(str(exc), [loaded_key])}", file=sys.stderr)
        return 1

    content = data["choices"][0]["message"]["content"]
    usage = data.get("usage") or {}
    trailer = {
        "firewall": "PASS",
        "requested_model": args.model,
        "served_model": data.get("model"),
        "prompt_tokens": usage.get("prompt_tokens"),
        "completion_tokens": usage.get("completion_tokens"),
        "total_tokens": usage.get("total_tokens"),
    }
    print(content)
    print(f"[carbon_deepseek_usage] {json.dumps(trailer)}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
