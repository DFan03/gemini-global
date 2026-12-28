#!/usr/bin/env python3
"""Export redacted, scripts-only snapshots and publish/sync to public GitHub repos.

Never modifies or rewrites history of local private repositories.
Exports `git archive HEAD` (or curated hub files) into an isolated staging dir,
strips agent-only control files and bulky/sensitive artifacts, redacts hostnames,
IPs, SSH ports, usernames, local paths, and token-like strings, runs a
fail-closed security grep, and publishes a clean commit via `gh` / `git`.
"""
from __future__ import annotations

import argparse
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

DEFAULT_CONFIG = (
    Path(__file__).resolve().parent.parent / "config" / "public_repos.json"
)
DEFAULT_EXPORT_ROOT = Path("/tmp/public_export")
MAX_FILE_BYTES = 5 * 1024 * 1024  # 5 MB

MIT_LICENSE_TEMPLATE = """MIT License

Copyright (c) 2026 {owner}

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""

EXCLUDED_EXACT_DIRS = {
    ".agents",
    ".git",
    ".pytest_cache",
    "__pycache__",
    "handoff",
    "runs",
    "results",
    "cache",
    "reference",
    "references",
    "outputs",
    "output",
    "deliverables",
    "logs",
    "visuals",
    "figures",
    "reports",
    "ready_to_test",
    "weights",
    "scratch",
    "Sci-Hub-MCP-Server",
}

EXCLUDED_PATH_PREFIXES = (
    ".agents/",
    "docs/agent_kit/",
    "docs/handover/",
    "docs/presentation_assets/",
    "docs/papers/",
    "handoff/",
    "scripts/systemd/",
)

EXCLUDED_PATH_REGEXES = [
    re.compile(r"(^|/)AGENTS\.md$"),
    re.compile(r"(^|/)CLAUDE\.md$"),
    re.compile(r"(^|/)TASK\.md$"),
    re.compile(r"(^|/)project_paths\.json$"),
    re.compile(r"(^|/)docs/HANDOFF[^/]*\.md$"),
    re.compile(r"(^|/)docs/PI_ONLY_.*"),
    re.compile(r"(^|/)docs/diag_gpu_idle_.*\.md$"),
    re.compile(r"(^|/)docs/fto_patent_audit_[^/]+/.*_seqs\.json$"),
    re.compile(r"(^|/)docs/fto_patent_audit_[^/]+/our_candidates_catalog\..*$"),
    re.compile(r"(^|/)docs/fto_patent_audit_[^/]+/fto_alignment_matrix\.json$"),
    re.compile(r"(^|/)(resume_state|.*queue.*|.*fleet_watchdog.*|.*fleet_registry.*)\.json$"),
    re.compile(r"(^|/)tests/test_hooks_and_guards\.py$"),
]

EXCLUDED_EXTS = {
    ".pdf", ".fasta", ".fa", ".a3m", ".xlsx", ".xls", ".html", ".htm",
    ".pdb", ".cif", ".mmcif", ".dcd", ".xtc", ".trr", ".nc", ".h5", ".hdf5",
    ".npz", ".pkl", ".pickle", ".pt", ".pth", ".ckpt", ".safetensors", ".bin",
    ".pse", ".tar", ".tgz", ".gz", ".zip", ".bz2", ".xz", ".7z", ".log",
    ".jsonl", ".chk", ".raw", ".mzml", ".pyc", ".key", ".pem",
}

TEXT_EXTS = {
    ".py", ".sh", ".md", ".txt", ".yaml", ".yml", ".json", ".toml",
    ".pml", ".r", ".tsv", ".csv", ".gitignore", ".gitkeep", ".example",
}

# Ordered redactions applied to text files in the exported snapshot only.
REDACTION_RULES: list[tuple[str, re.Pattern[str], str]] = [
    ("public_ip_cloud", re.compile(r"\b183\.232\.\d{1,3}\.\d{1,3}\b"), "<GPU_HOST>"),
    ("lan_ip", re.compile(r"\b192\.168\.\d{1,3}\.\d{1,3}\b"), "<LAN_IP>"),
    ("private_10_ip", re.compile(r"\b10\.\d{1,3}\.\d{1,3}\.\d{1,3}\b"), "<PRIVATE_IP>"),
    ("tailscale_ip", re.compile(r"\b100\.\d{1,3}\.\d{1,3}\.\d{1,3}\b"), "<VPN_IP>"),
    ("ssh_port_27772", re.compile(r":27772\b"), ":<SSH_PORT>"),
    ("port_27772", re.compile(r"\b27772\b"), "<SSH_PORT>"),
    ("ssh_port_13226", re.compile(r":13226\b"), ":<SSH_PORT>"),
    ("port_13226", re.compile(r"\b13226\b"), "<SSH_PORT>"),
    ("burst_hostname", re.compile(r"\bip\.sz2\.suanlix\.cn\b", re.I), "<BURST_HOST>"),
    ("hpc_hostname", re.compile(r"\blogin\.delftblue\.tudelft\.nl\b", re.I), "<HPC_HOST>"),
    ("local_mac_host", re.compile(r"\bDonglis-MacBook-Pro\.local\b", re.I), "<LOCAL_HOST>"),
    ("user_at_host", re.compile(r"\b(dongli|prd|mini|a000000|donglifan)@[A-Za-z0-9._-]+\b", re.I), "<USER>@<HOST>"),
    ("user_at", re.compile(r"\b(dongli|prd|mini|a000000|donglifan)@", re.I), "<USER>@"),
    ("data_root_pd", re.compile(r"/data/dongli/protein-design\b"), "<DATA_ROOT>/protein-design"),
    ("data_root", re.compile(r"/data/dongli\b"), "<DATA_ROOT>"),
    ("ctrl_root", re.compile(r"/home/prd/protein-design\b"), "<CONTROL_ROOT>"),
    ("home_prd", re.compile(r"/home/prd\b"), "<HOME>"),
    ("home_mini", re.compile(r"/home/mini\b"), "<HOME>"),
    ("users_mac", re.compile(r"/Users/a000000\b"), "<HOME>"),
    ("host_alias_prd_ai", re.compile(r"\bprd-ai\b"), "<CONTROL_HOST>"),
    ("host_alias_clients", re.compile(r"\b(df-vmlinux|linuxbox-lan|linuxbox|ccbox-admin|ccbox)\b", re.I), "<WORKSTATION>"),
    ("username_literal", re.compile(r"\b(dongli|donglifan|a000000)\b", re.I), "<USER>"),
    ("openai_like_token", re.compile(r"(?<![A-Za-z0-9])sk-[A-Za-z0-9_-]{12,}"), "REDACTED_API_KEY"),
    ("gh_pat_token", re.compile(r"\b(ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})\b"), "REDACTED_GH_TOKEN"),
    ("aws_key", re.compile(r"(?<![A-Z0-9])AKIA[0-9A-Z]{16}(?![A-Z0-9])"), "REDACTED_AWS_KEY"),
    ("google_key", re.compile(r"\bAIza[0-9A-Za-z_-]{20,}\b"), "REDACTED_GOOGLE_KEY"),
]

# Fail-closed security grep patterns checked AFTER redaction.
SAFE_IP_LITERALS = {"127.0.0.1", "0.0.0.0", "1.2.3.4", "12.4.1.0", "12.8.5.5", "9.5.1.17", "3.1.1.22", "0.0.43.2", "2.60.40.10"}
FAIL_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("port_27772", re.compile(r"\b27772\b")),
    ("port_13226", re.compile(r"\b13226\b")),
    ("sk_token", re.compile(r"(?<![A-Za-z0-9])sk-[A-Za-z0-9_-]{12,}")),
    ("ghp_token", re.compile(r"ghp_[A-Za-z0-9]{12,}|github_pat_[A-Za-z0-9_]{12,}")),
    ("akia_key", re.compile(r"(?<![A-Z0-9])AKIA[0-9A-Z]{16}(?![A-Z0-9])")),
    ("private_key", re.compile(r"BEGIN [A-Z ]*PRIVATE KEY")),
]
IP_PATTERN = re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b")


def should_exclude(rel_path: str) -> bool:
    rel_path = rel_path[2:] if rel_path.startswith("./") else rel_path.lstrip("/")
    if not rel_path:
        return True
    parts = rel_path.split("/")
    if any(part in EXCLUDED_EXACT_DIRS for part in parts[:-1]):
        return True
    if parts[-1] in EXCLUDED_EXACT_DIRS:
        return True
    if any(rel_path.startswith(pref) for pref in EXCLUDED_PATH_PREFIXES):
        return True
    if any(rx.search(rel_path) for rx in EXCLUDED_PATH_REGEXES):
        return True
    if rel_path.startswith("docs/img/"):
        return False
    ext = Path(rel_path).suffix.lower()
    if ext in EXCLUDED_EXTS:
        return True
    if os.path.basename(rel_path).startswith(".env") or rel_path.endswith(".env"):
        return True
    return False


def is_text_file(path: Path) -> bool:
    if path.suffix.lower() in TEXT_EXTS or path.name in {".gitignore", "LICENSE"}:
        return True
    try:
        chunk = path.read_bytes()[:4096]
    except OSError:
        return False
    return b"\x00" not in chunk


def redact_text(text: str) -> tuple[str, dict[str, int]]:
    counts: dict[str, int] = {}
    out = text
    for name, rx, repl in REDACTION_RULES:
        out, n = rx.subn(repl, out)
        if n:
            counts[name] = counts.get(name, 0) + n
    return out, counts


def rewrite_readme_for_public(
    text: str, repo_entry: dict, all_repos: list[dict]
) -> str:
    out = text
    if repo_entry["kind"] == "hub":
        for item in all_repos:
            if item["kind"] == "git":
                local_dir = Path(item["source_dir"]).name
                out = out.replace(f"({local_dir}/README.md)", f"({item['public_url']})")
        out = out.replace("`factorC-binder` (`main`, private remote)", f"[`DFan03/factorC-binder`](https://github.com/DFan03/factorC-binder)")
        out = out.replace("`peptide_tag` (`main`, local git)", f"[`DFan03/peptide-tag`](https://github.com/DFan03/peptide-tag)")
        out = out.replace("`mTGase` (`master`, local git)", f"[`DFan03/mTGase`](https://github.com/DFan03/mTGase)")
        out = out.replace("`tgf_beta` (`master`, local git)", f"[`DFan03/tgf-beta`](https://github.com/DFan03/tgf-beta)")
    else:
        # Avoid broken links to internal-only AGENTS.md / HANDOFF.md
        out = out.replace("[`AGENTS.md`](AGENTS.md)", "`config/` gate schema")
        out = out.replace("[`docs/HANDOFF.md`](docs/HANDOFF.md)", "`docs/` reports")
    out = out.replace('ssh work "', 'ssh <GPU_HOST> "')

    if "## License" not in out:
        out = out.rstrip() + "\n\n---\n\n## License\n\nReleased under the [MIT License](LICENSE).\n"
    return out


def export_git_snapshot(source_dir: Path, dest_dir: Path) -> None:
    archive_bytes = subprocess.check_output(
        ["git", "-C", str(source_dir), "archive", "--format=tar", "HEAD"]
    )
    with tarfile.open(fileobj=io.BytesIO(archive_bytes), mode="r:") as tf:
        for member in tf.getmembers():
            if not member.isfile():
                continue
            rel = member.name[2:] if member.name.startswith("./") else member.name.lstrip("/")
            if should_exclude(rel):
                continue
            out_path = dest_dir / rel
            out_path.parent.mkdir(parents=True, exist_ok=True)
            fobj = tf.extractfile(member)
            if fobj is None:
                continue
            out_path.write_bytes(fobj.read())
            if member.mode & 0o111:
                out_path.chmod(0o755)


def export_hub_snapshot(source_dir: Path, dest_dir: Path) -> None:
    readme = source_dir / "README.md"
    if readme.is_file():
        (dest_dir / "README.md").write_bytes(readme.read_bytes())
    scripts_src = source_dir / "scripts"
    if scripts_src.is_dir():
        scripts_dst = dest_dir / "scripts"
        scripts_dst.mkdir(parents=True, exist_ok=True)
        for item in sorted(scripts_src.iterdir()):
            if item.name == "__pycache__" or item.is_symlink():
                continue
            if item.is_file() and not should_exclude(f"scripts/{item.name}"):
                shutil.copy2(item, scripts_dst / item.name)
    (dest_dir / ".gitignore").write_text(
        "__pycache__/\n*.pyc\n.DS_Store\n.env\n*.env\n", encoding="utf-8"
    )


def security_audit_snapshot(dest_dir: Path) -> list[str]:
    errors: list[str] = []
    for path in sorted(dest_dir.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(dest_dir).as_posix()
        if rel.startswith(".git/"):
            continue
        sz = path.stat().st_size
        if sz > MAX_FILE_BYTES:
            errors.append(f"file exceeds 5MB ({sz} B): {rel}")
        if should_exclude(rel):
            errors.append(f"excluded path leaked into snapshot: {rel}")
        if not is_text_file(path):
            continue
        txt = path.read_text(encoding="utf-8", errors="ignore")
        for pname, rx in FAIL_PATTERNS:
            if rx.search(txt):
                errors.append(f"fail pattern {pname} matched in {rel}")
        for idx, line in enumerate(txt.splitlines(), 1):
            for m in IP_PATTERN.findall(line):
                if m in SAFE_IP_LITERALS:
                    continue
                if re.search(r"(jax|libtpu|torch|cudnn|cuda|atomworks|cath|version|loopback)", line, re.I):
                    continue
                errors.append(f"unredacted IP-like {m} in {rel}:{idx}")
    return errors


def build_snapshot(repo_entry: dict, cfg: dict, export_root: Path) -> tuple[Path, dict]:
    src = Path(os.path.expanduser(repo_entry["source_dir"])).resolve()
    dest = export_root / repo_entry["id"]
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True, exist_ok=True)

    if repo_entry["kind"] == "git":
        export_git_snapshot(src, dest)
    elif repo_entry["kind"] == "hub":
        export_hub_snapshot(src, dest)
    else:
        raise ValueError(f"Unknown repo kind: {repo_entry['kind']}")

    # Write MIT LICENSE
    (dest / "LICENSE").write_text(
        MIT_LICENSE_TEMPLATE.format(owner=cfg["owner"]), encoding="utf-8"
    )

    # Rewrite README for public links & license note, then redact all text files
    readme_path = dest / "README.md"
    if readme_path.is_file():
        rtxt = readme_path.read_text(encoding="utf-8")
        rtxt = rewrite_readme_for_public(rtxt, repo_entry, cfg["repos"])
        readme_path.write_text(rtxt, encoding="utf-8")

    redaction_totals: dict[str, int] = {}
    file_count = 0
    total_bytes = 0
    for path in sorted(dest.rglob("*")):
        if not path.is_file():
            continue
        file_count += 1
        if is_text_file(path):
            orig = path.read_text(encoding="utf-8", errors="ignore")
            red, counts = redact_text(orig)
            if red != orig:
                path.write_text(red, encoding="utf-8")
            for k, v in counts.items():
                redaction_totals[k] = redaction_totals.get(k, 0) + v
        total_bytes += path.stat().st_size

    errors = security_audit_snapshot(dest)
    if errors:
        raise RuntimeError(
            f"FAIL-CLOSED security audit aborted {repo_entry['id']}:\n  "
            + "\n  ".join(errors[:20])
        )

    return dest, {
        "files": file_count,
        "bytes": total_bytes,
        "redactions": redaction_totals,
    }


def gh_repo_exists(slug: str) -> bool:
    rc = subprocess.run(
        ["gh", "repo", "view", slug, "--json", "name"],
        capture_output=True, text=True, check=False,
    ).returncode
    return rc == 0


def publish_snapshot(repo_entry: dict, dest: Path, cfg: dict, dry_run: bool) -> str:
    slug = repo_entry["public_repo"]
    if dry_run:
        return "dry-run (not pushed)"

    exists = gh_repo_exists(slug)
    if not exists:
        subprocess.run(["git", "-C", str(dest), "init", "-b", "main"], check=True)
        subprocess.run(["git", "-C", str(dest), "add", "-A"], check=True)
        subprocess.run(
            [
                "git", "-C", str(dest),
                "-c", "user.name=Dongli Fan",
                "-c", "user.email=DFan03@users.noreply.github.com",
                "commit", "-m", "Initial public release: workflow scripts + showcase README",
            ],
            check=True,
        )
        subprocess.run(
            [
                "gh", "repo", "create", slug,
                "--public",
                "--description", repo_entry["description"],
                "--source", str(dest),
                "--push",
            ],
            check=True,
        )
        topics = repo_entry.get("topics") or cfg.get("default_topics", [])
        if topics:
            cmd = ["gh", "repo", "edit", slug]
            for t in topics:
                cmd += ["--add-topic", t]
            subprocess.run(cmd, check=True)
        sha = subprocess.check_output(
            ["git", "-C", str(dest), "rev-parse", "--short", "HEAD"], text=True
        ).strip()
        return f"created+pushed ({sha})"

    # Incremental sync onto existing public repo without touching private history
    clone_dir = dest.parent / f".clone_{repo_entry['id']}"
    if clone_dir.exists():
        shutil.rmtree(clone_dir)
    subprocess.run(
        ["gh", "repo", "clone", slug, str(clone_dir), "--", "--depth=1"],
        check=True,
    )
    # Remove tracked files in clone_dir, copy fresh snapshot files in
    for item in list(clone_dir.iterdir()):
        if item.name == ".git":
            continue
        if item.is_dir():
            shutil.rmtree(item)
        else:
            item.unlink()
    for item in dest.iterdir():
        target = clone_dir / item.name
        if item.is_dir():
            shutil.copytree(item, target)
        else:
            shutil.copy2(item, target)
    subprocess.run(["git", "-C", str(clone_dir), "add", "-A"], check=True)
    diff_rc = subprocess.run(
        ["git", "-C", str(clone_dir), "diff", "--cached", "--quiet"], check=False
    ).returncode
    if diff_rc == 0:
        sha = subprocess.check_output(
            ["git", "-C", str(clone_dir), "rev-parse", "--short", "HEAD"], text=True
        ).strip()
        shutil.rmtree(clone_dir)
        return f"up-to-date ({sha})"
    subprocess.run(
        [
            "git", "-C", str(clone_dir),
            "-c", "user.name=Dongli Fan",
            "-c", "user.email=DFan03@users.noreply.github.com",
            "commit", "-m", "chore: sync redacted public snapshot",
        ],
        check=True,
    )
    subprocess.run(["git", "-C", str(clone_dir), "push"], check=True)
    sha = subprocess.check_output(
        ["git", "-C", str(clone_dir), "rev-parse", "--short", "HEAD"], text=True
    ).strip()
    shutil.rmtree(clone_dir)
    return f"pushed ({sha})"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    ap.add_argument("--export-root", type=Path, default=DEFAULT_EXPORT_ROOT)
    ap.add_argument("--project", action="append", default=[], help="Repo id to publish (repeatable)")
    ap.add_argument("--all", action="store_true", help="Publish all configured repos + hub")
    ap.add_argument("--dry-run", action="store_true", help="Build & audit snapshots without pushing")
    args = ap.parse_args()

    cfg = json.loads(args.config.read_text(encoding="utf-8"))
    selected_ids = set(args.project)
    targets = [
        r for r in cfg["repos"]
        if args.all or r["id"] in selected_ids
    ]
    if not targets:
        ap.error("Specify --all or at least one --project <id>")

    if not args.dry_run:
        auth = subprocess.run(["gh", "auth", "status"], capture_output=True, text=True)
        if auth.returncode != 0:
            print(f"GitHub auth check failed:\n{auth.stderr}", file=sys.stderr)
            return 1

    args.export_root.mkdir(parents=True, exist_ok=True)
    summary = []
    for entry in targets:
        dest, stats = build_snapshot(entry, cfg, args.export_root)
        status = publish_snapshot(entry, dest, cfg, args.dry_run)
        summary.append({
            "project": entry["id"],
            "public_url": entry["public_url"],
            "files": stats["files"],
            "bytes": stats["bytes"],
            "redactions": sum(stats["redactions"].values()),
            "redaction_detail": stats["redactions"],
            "status": status,
        })
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
