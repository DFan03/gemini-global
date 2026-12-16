#!/usr/bin/env python3
"""Argon Automated Multi-Gate Auditor (HTML offline/DOM, Binder Sequences, Metrics TSV & Privacy).

Pure Python 3.10+ stdlib CLI used by Ar · Argon (~/.gemini/skills/argon-quality-auditor/) and He · Helium.
Exits 0 (ACCEPTED) when all requested checks pass with zero defects, or 1 (NEEDS_FIX) otherwise.

Project-specific rules live in plugins, NOT here: every `<git root>/.agents/audit_plugins/*.py` (found by
walking up from CWD and from the audited files) is imported and its `register(registry)` called (see
PluginRegistry). Hidden flags: `--plugin PATH` loads an extra plugin file, `--no-plugins` disables discovery.
No plugin present -> generic behaviour.
"""
from __future__ import annotations

import argparse
import csv
import json
import pathlib
import re
import sys
from collections import Counter
from dataclasses import asdict, dataclass
from html.parser import HTMLParser
import importlib.util
from typing import Any, Callable


VOID_HTML_TAGS: frozenset[str] = frozenset(
    {
        "area",
        "base",
        "br",
        "col",
        "embed",
        "hr",
        "img",
        "input",
        "link",
        "meta",
        "param",
        "source",
        "track",
        "wbr",
    }
)

URL_ATTRS: frozenset[str] = frozenset(
    {"src", "href", "xlink:href", "poster", "data", "action", "srcset"}
)

CANONICAL_AAS: frozenset[str] = frozenset("ACDEFGHIKLMNPQRSTVWY")
RFD4_EXEMPT_PREFIXES: tuple[str, ...] = ("RFD4-", "rfd4raw_")
SEQUON_RE: re.Pattern[str] = re.compile(r"N[^P][ST]")

EXTERNAL_URL_RE: re.Pattern[str] = re.compile(r"^\s*(?:https?:)?//", re.IGNORECASE)
CSS_EXTERNAL_URL_RE: re.Pattern[str] = re.compile(
    r"""(?:@import\s+(?:url\()?\s*['"]?(?:https?:)?//|url\(\s*['"]?(?:https?:)?//)""",
    re.IGNORECASE,
)

# Match candidate 4-octet IPv4 addresses (0-255 per octet), including before a sentence-final period
IPV4_CANDIDATE_RE: re.Pattern[str] = re.compile(
    r"(?<![0-9])(?<!\d\.)"
    r"(?:25[0-5]|2[0-4][0-9]|1[0-9]{2}|[1-9]?[0-9])"
    r"(?:\.(?:25[0-5]|2[0-4][0-9]|1[0-9]{2}|[1-9]?[0-9])){3}"
    r"(?![0-9]|\.[0-9])"
)
SAFE_IPV4S: frozenset[str] = frozenset({"127.0.0.1", "0.0.0.0", "255.255.255.255"})
VERSION_PREFIX_RE: re.Pattern[str] = re.compile(
    r"(?:\b(?:version|ver\.?|release)\s+|[A-Za-z0-9]+-|\b[vV])$",
    re.IGNORECASE,
)

# Match bare /tmp or /tmp/... while NOT matching /data/dongli/tmp
BARE_TMP_RE: re.Pattern[str] = re.compile(r"(?<![A-Za-z0-9_/-])/tmp(?:/|\b)")
MS_STANDARD_RE: re.Pattern[str] = re.compile(
    r"\bMS_STANDARD(?:\.md)?\b|\bms_data_incoming\b",
    re.IGNORECASE,
)
SECRET_KEY_RE: re.Pattern[str] = re.compile(
    r"-----BEGIN (?:RSA |OPENSSH |EC |DSA )?PRIVATE KEY-----"
    r"|\bsk-[A-Za-z0-9]{28,}\b"
    r"|\bghp_[A-Za-z0-9]{30,}\b"
    r"|\bgithub_pat_[A-Za-z0-9_]{30,}\b"
    r"|\bAKIA[0-9A-Z]{16}\b"
)
SSH_DIRECT_HOST_RE: re.Pattern[str] = re.compile(
    r"\bssh\s+(?:-[^\s]+\s+)*(?:[A-Za-z0-9._-]+@)?([A-Za-z0-9.-]+\.[A-Za-z]{2,})\b"
)
ALLOWED_SSH_HOSTS: frozenset[str] = frozenset({"github.com", "gitlab.com", "bitbucket.org"})

REPO_ROOT: pathlib.Path = pathlib.Path(__file__).resolve().parents[3]
META_GOVERNANCE_EXACT: frozenset[str] = frozenset(
    {
        "CLAUDE.md",
        "AGENTS.md",
        "docs/agent_playbook.md",
    }
)
META_GOVERNANCE_PREFIXES: tuple[str, ...] = (
    "agents/",
    ".agents/",
    "tests/",
    ".claude/",
    "docs/agent_kit/",
)

BINARY_SUFFIXES: frozenset[str] = frozenset(
    {".pdf", ".xlsx", ".xls", ".pse", ".png", ".jpg", ".jpeg", ".gif", ".gz", ".zip", ".pt", ".pyc"}
)
SKIP_DIRS: frozenset[str] = frozenset({".git", "__pycache__", ".pytest_cache", "node_modules"})


@dataclass(frozen=True)
class AuditIssue:
    """Single deterministic defect located at a specific file and 1-based line."""

    file: str
    line: int
    rule: str
    message: str


class _OfflineHTMLAuditor(HTMLParser):
    """Streaming HTML5 tag-balance and external-CDN link detector."""

    def __init__(self, file_label: str) -> None:
        super().__init__(convert_charrefs=False)
        self.file_label = file_label
        self.issues: list[AuditIssue] = []
        self.has_doctype = False
        self._stack: list[tuple[str, int]] = []
        self._in_style = False
        self._style_start_line = 1
        self._style_chunks: list[str] = []

    def handle_decl(self, decl: str) -> None:
        if decl.strip().lower().startswith("doctype html"):
            self.has_doctype = True

    def _inspect_attrs(self, tag: str, attrs: list[tuple[str, str | None]], line: int) -> None:
        for attr_name, attr_val in attrs:
            if not attr_val:
                continue
            key = attr_name.lower()
            if key in URL_ATTRS and EXTERNAL_URL_RE.search(attr_val):
                self.issues.append(
                    AuditIssue(
                        file=self.file_label,
                        line=line,
                        rule="HTML_EXTERNAL_CDN",
                        message=f"<{tag} {attr_name}={attr_val!r}> uses external network URL (zero-CDN rule)",
                    )
                )
            elif key == "style" and CSS_EXTERNAL_URL_RE.search(attr_val):
                self.issues.append(
                    AuditIssue(
                        file=self.file_label,
                        line=line,
                        rule="HTML_EXTERNAL_CDN",
                        message=f"<{tag} style=...> imports external network URL",
                    )
                )

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        line, _ = self.getpos()
        low = tag.lower()
        self._inspect_attrs(low, attrs, line)
        if low in VOID_HTML_TAGS:
            return
        self._stack.append((low, line))
        if low == "style":
            self._in_style = True
            self._style_start_line = line
            self._style_chunks = []

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        line, _ = self.getpos()
        self._inspect_attrs(tag.lower(), attrs, line)

    def handle_data(self, data: str) -> None:
        if self._in_style:
            self._style_chunks.append(data)

    def handle_endtag(self, tag: str) -> None:
        line, _ = self.getpos()
        low = tag.lower()
        if low in VOID_HTML_TAGS:
            return
        if low == "style" and self._in_style:
            css_body = "".join(self._style_chunks)
            if CSS_EXTERNAL_URL_RE.search(css_body):
                self.issues.append(
                    AuditIssue(
                        file=self.file_label,
                        line=self._style_start_line,
                        rule="HTML_EXTERNAL_CDN",
                        message="<style> block contains external @import or url(http...)",
                    )
                )
            self._in_style = False
            self._style_chunks = []

        if not self._stack:
            self.issues.append(
                AuditIssue(
                    file=self.file_label,
                    line=line,
                    rule="HTML_UNBALANCED_TAG",
                    message=f"unexpected closing tag </{low}> with empty open-tag stack",
                )
            )
            return

        top_tag, open_line = self._stack[-1]
        if top_tag == low:
            self._stack.pop()
            return

        # Search stack to give clear diagnostics and recover cleanly without cascade noise
        matching_idx = next(
            (idx for idx in range(len(self._stack) - 1, -1, -1) if self._stack[idx][0] == low),
            None,
        )
        if matching_idx is not None:
            unclosed = self._stack[matching_idx + 1 :]
            del self._stack[matching_idx:]
            for unc_tag, unc_line in reversed(unclosed):
                self.issues.append(
                    AuditIssue(
                        file=self.file_label,
                        line=unc_line,
                        rule="HTML_UNBALANCED_TAG",
                        message=f"<{unc_tag}> opened at line {unc_line} was not closed before </{low}> at line {line}",
                    )
                )
        else:
            self.issues.append(
                AuditIssue(
                    file=self.file_label,
                    line=line,
                    rule="HTML_UNBALANCED_TAG",
                    message=f"mismatched closing tag </{low}> (expected </{top_tag}> opened at line {open_line})",
                )
            )

    def finalize(self) -> list[AuditIssue]:
        if not self.has_doctype:
            self.issues.append(
                AuditIssue(
                    file=self.file_label,
                    line=1,
                    rule="HTML_MISSING_DOCTYPE",
                    message="missing <!DOCTYPE html> declaration",
                )
            )
        for unc_tag, unc_line in reversed(self._stack):
            self.issues.append(
                AuditIssue(
                    file=self.file_label,
                    line=unc_line,
                    rule="HTML_UNBALANCED_TAG",
                    message=f"unclosed <{unc_tag}> tag at end of document",
                )
            )
        self._stack.clear()
        return self.issues


def _is_version_like_ipv4(line: str, start: int, end: int) -> bool:
    """Return True if a 4-octet match is actually a version tag like v1.2.3.4."""
    prefix = line[max(0, start - 16) : start]
    if VERSION_PREFIX_RE.search(prefix):
        return True
    suffix = line[end : end + 6]
    if len(suffix) >= 2 and suffix[0] == "." and suffix[1].isdigit():
        return True
    if suffix.startswith(("-rc", "-alpha", "-beta")):
        return True
    return False


def _is_design_or_server_script(path: pathlib.Path) -> bool:
    """Return True when bare /tmp checks apply (scripts/design/ or scripts/server/ code)."""
    norm = path.as_posix()
    return (
        ("scripts/design/" in norm or "scripts/server/" in norm)
        and path.suffix in {".py", ".sh", ".bash"}
    )


def _is_ms_rule_meta_file(path: pathlib.Path) -> bool:
    """Return True for meta-governance, firewall, and test files allowed to name generic MS rule tokens."""
    try:
        rel_posix = path.resolve().relative_to(REPO_ROOT).as_posix()
        return rel_posix in META_GOVERNANCE_EXACT or rel_posix.startswith(META_GOVERNANCE_PREFIXES)
    except ValueError:
        pass
    if not path.is_absolute():
        norm = path.as_posix().lstrip("./")
        return norm in META_GOVERNANCE_EXACT or norm.startswith(META_GOVERNANCE_PREFIXES)
    norm = path.as_posix()
    if norm.endswith(("/CLAUDE.md", "/AGENTS.md", "/docs/agent_playbook.md")):
        return True
    return any(seg in norm for seg in ("/agents/", "/.agents/", "/.claude/", "/docs/agent_kit/"))


def scan_privacy_text(text: str, path: pathlib.Path) -> list[AuditIssue]:
    """Scan text content for IPv4 leaks, key leaks, MS rule leaks, direct SSH hosts, and /tmp misuse."""
    label = str(path)
    issues: list[AuditIssue] = []
    check_tmp = _is_design_or_server_script(path)
    check_ms_leak = not _is_ms_rule_meta_file(path)

    for lineno, line in enumerate(text.splitlines(), start=1):
        for match in IPV4_CANDIDATE_RE.finditer(line):
            ip_str = match.group(0)
            if ip_str in SAFE_IPV4S:
                continue
            if _is_version_like_ipv4(line, match.start(), match.end()):
                continue
            issues.append(
                AuditIssue(
                    file=label,
                    line=lineno,
                    rule="PRIVACY_IPV4_LEAK",
                    message=f"potential server/network IPv4 address '{ip_str}' detected",
                )
            )

        if SECRET_KEY_RE.search(line):
            issues.append(
                AuditIssue(
                    file=label,
                    line=lineno,
                    rule="PRIVACY_KEY_LEAK",
                    message="potential private key or API secret token detected",
                )
            )

        if check_ms_leak and MS_STANDARD_RE.search(line):
            issues.append(
                AuditIssue(
                    file=label,
                    line=lineno,
                    rule="PRIVACY_MS_LEAK",
                    message="confidential server-only MS_STANDARD / MS path reference detected",
                )
            )

        for ssh_match in SSH_DIRECT_HOST_RE.finditer(line):
            host = ssh_match.group(1).lower()
            if host not in ALLOWED_SSH_HOSTS:
                issues.append(
                    AuditIssue(
                        file=label,
                        line=lineno,
                        rule="PRIVACY_HOSTNAME_LEAK",
                        message=f"direct SSH hostname '{host}' detected (must use ssh alias 'work')",
                    )
                )

        if check_tmp:
            stripped = line.lstrip()
            if not stripped.startswith("#") and BARE_TMP_RE.search(line):
                issues.append(
                    AuditIssue(
                        file=label,
                        line=lineno,
                        rule="SERVER_TMP_MISUSE",
                        message="bare '/tmp' path in server/design script (must use '/data/dongli/tmp')",
                    )
                )

    return issues


def check_privacy_paths(paths: list[pathlib.Path]) -> tuple[list[AuditIssue], int]:
    """Scan one or more files or directories recursively for privacy and server-rule violations."""
    issues: list[AuditIssue] = []
    checked = 0

    def _visit_file(file_path: pathlib.Path) -> None:
        nonlocal checked
        if file_path.suffix.lower() in BINARY_SUFFIXES:
            return
        try:
            content = file_path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            return
        checked += 1
        issues.extend(scan_privacy_text(content, file_path))

    for target in paths:
        if not target.exists():
            issues.append(
                AuditIssue(file=str(target), line=1, rule="FILE_NOT_FOUND", message="path does not exist")
            )
            continue
        if target.is_file():
            _visit_file(target)
        elif target.is_dir():
            for child in sorted(target.rglob("*")):
                if any(part in SKIP_DIRS for part in child.parts):
                    continue
                if child.is_file():
                    _visit_file(child)

    return issues, checked


def check_html_file(path: pathlib.Path) -> list[AuditIssue]:
    """Validate HTML5 doctype, balanced tags, zero external CDN URLs, and zero privacy leaks."""
    label = str(path)
    if not path.is_file():
        return [AuditIssue(file=label, line=1, rule="FILE_NOT_FOUND", message="HTML file does not exist")]
    text = path.read_text(encoding="utf-8")
    if not text.strip():
        return [AuditIssue(file=label, line=1, rule="EMPTY_FILE", message="HTML file is empty")]

    parser = _OfflineHTMLAuditor(label)
    parser.feed(text)
    parser.close()
    issues = list(parser.finalize())
    issues.extend(scan_privacy_text(text, path))
    return issues


def _is_rfd4_raw_exempt(row: dict[str, str], name_val: str) -> bool:
    """Return True if candidate is explicitly labeled as unmodified pre-MPNN RFD4."""
    candidates = [name_val.strip(), (row.get("design_id") or "").strip()]
    return any(val.startswith(RFD4_EXEMPT_PREFIXES) for val in candidates if val)


def check_sequences_tsv(
    path: pathlib.Path,
    seq_col: str = "sequence",
    name_col: str = "name",
    forbid_sequon: bool = False,
    exempt_rfd4_sequon: bool = False,
    pro_waivers: tuple[Callable[..., str | None], ...] = (),
) -> list[AuditIssue]:
    """Enforce 0 Cys globally, 0 Pro on non-RFD4-* rows (unless waived by a project plugin), and optional 0 N-X-S/T sequons."""
    label = str(path)
    if not path.is_file():
        return [AuditIssue(file=label, line=1, rule="FILE_NOT_FOUND", message="TSV file does not exist")]

    text = path.read_text(encoding="utf-8")
    issues = scan_privacy_text(text, path)
    lines = text.splitlines()
    if not lines:
        issues.append(AuditIssue(file=label, line=1, rule="EMPTY_TSV", message="TSV file is empty"))
        return issues

    reader = csv.DictReader(lines, delimiter="\t")
    fieldnames = reader.fieldnames or []
    if seq_col not in fieldnames:
        issues.append(
            AuditIssue(
                file=label,
                line=1,
                rule="MISSING_COLUMN",
                message=f"sequence column {seq_col!r} not found in TSV header {fieldnames}",
            )
        )
        return issues

    effective_name_col = name_col
    if effective_name_col not in fieldnames:
        if name_col == "name" and "design_id" in fieldnames:
            effective_name_col = "design_id"
        else:
            issues.append(
                AuditIssue(
                    file=label,
                    line=1,
                    rule="MISSING_COLUMN",
                    message=f"name column {name_col!r} not found in TSV header {fieldnames}",
                )
            )
            return issues

    row_count = 0
    for row_idx, row in enumerate(reader, start=2):
        row_count += 1
        raw_name = (row.get(effective_name_col) or "").strip() or f"row_{row_idx}"
        raw_seq = (row.get(seq_col) or "").strip().upper()
        if not raw_seq:
            issues.append(
                AuditIssue(
                    file=label,
                    line=row_idx,
                    rule="EMPTY_SEQUENCE",
                    message=f"{raw_name}: sequence cell is empty",
                )
            )
            continue

        invalid_chars = sorted(set(raw_seq) - CANONICAL_AAS)
        if invalid_chars:
            issues.append(
                AuditIssue(
                    file=label,
                    line=row_idx,
                    rule="INVALID_AA_CHAR",
                    message=f"{raw_name}: non-canonical residue character(s) {''.join(invalid_chars)!r}",
                )
            )

        cys_count = raw_seq.count("C")
        if cys_count > 0:
            issues.append(
                AuditIssue(
                    file=label,
                    line=row_idx,
                    rule="CYS_VIOLATION",
                    message=f"{raw_name}: contains {cys_count} Cys residue(s) (0 Cys required across all designs)",
                )
            )

        is_rfd4 = _is_rfd4_raw_exempt(row, raw_name)
        pro_count = raw_seq.count("P")
        if pro_count > 0 and not is_rfd4:
            waiver_msg: str | None = None
            for _waiver in pro_waivers:
                waiver_msg = _waiver(row, raw_name, raw_seq, pro_count)
                if waiver_msg is not None:
                    break
            if waiver_msg is not None:
                if waiver_msg:
                    issues.append(
                        AuditIssue(
                            file=label,
                            line=row_idx,
                            rule="PRO_VIOLATION",
                            message=waiver_msg,
                        )
                    )
            else:
                issues.append(
                    AuditIssue(
                        file=label,
                        line=row_idx,
                        rule="PRO_VIOLATION",
                        message=(
                            f"{raw_name}: contains {pro_count} Pro residue(s) "
                            "(0 Pro required unless explicitly prefixed RFD4-* / rfd4raw_*)"
                        ),
                    )
                )

        if forbid_sequon and not (exempt_rfd4_sequon and is_rfd4):
            sequons = SEQUON_RE.findall(raw_seq)
            if sequons:
                issues.append(
                    AuditIssue(
                        file=label,
                        line=row_idx,
                        rule="SEQUON_VIOLATION",
                        message=f"{raw_name}: contains {len(sequons)} N-X-S/T glycan sequon(s) {sequons}",
                    )
                )

    if row_count == 0:
        issues.append(AuditIssue(file=label, line=1, rule="EMPTY_TSV", message="TSV has header only (0 rows)"))

    return issues


def check_metrics_tsv(path: pathlib.Path, name_col: str = "name") -> list[AuditIssue]:
    """Validate handover/summary metrics TSV integrity, numeric bounds, and privacy hygiene."""
    label = str(path)
    if not path.is_file():
        return [AuditIssue(file=label, line=1, rule="FILE_NOT_FOUND", message="TSV file does not exist")]

    text = path.read_text(encoding="utf-8")
    issues = scan_privacy_text(text, path)
    lines = text.splitlines()
    if not lines:
        issues.append(AuditIssue(file=label, line=1, rule="EMPTY_TSV", message="TSV file is empty"))
        return issues

    reader = csv.DictReader(lines, delimiter="\t")
    fieldnames = reader.fieldnames or []
    if name_col not in fieldnames:
        issues.append(
            AuditIssue(
                file=label,
                line=1,
                rule="MISSING_COLUMN",
                message=f"name column {name_col!r} not found in TSV header {fieldnames}",
            )
        )
        return issues

    seen_names: set[str] = set()
    row_count = 0
    bounded_cols: tuple[tuple[str, float, float], ...] = (
        ("iptm", 0.0, 1.0),
        ("ipsae", 0.0, 1.0),
        ("plddt", 0.0, 100.0),
        ("glycan_block_score", 0.0, 1.0),
    )

    for row_idx, row in enumerate(reader, start=2):
        row_count += 1
        name_val = (row.get(name_col) or "").strip()
        if not name_val:
            issues.append(
                AuditIssue(file=label, line=row_idx, rule="EMPTY_NAME", message="row has empty name")
            )
            continue
        if name_val in seen_names:
            issues.append(
                AuditIssue(
                    file=label,
                    line=row_idx,
                    rule="DUPLICATE_NAME",
                    message=f"duplicate candidate name {name_val!r}",
                )
            )
        seen_names.add(name_val)

        for col, lo, hi in bounded_cols:
            raw_val = (row.get(col) or "").strip()
            if not raw_val or raw_val == "N/A":
                continue
            try:
                val = float(raw_val)
            except ValueError:
                issues.append(
                    AuditIssue(
                        file=label,
                        line=row_idx,
                        rule="INVALID_METRIC_NUMBER",
                        message=f"{name_val}: {col}={raw_val!r} is not a valid float or 'N/A'",
                    )
                )
                continue
            if not (lo <= val <= hi):
                issues.append(
                    AuditIssue(
                        file=label,
                        line=row_idx,
                        rule="METRIC_OUT_OF_RANGE",
                        message=f"{name_val}: {col}={val} outside [{lo}, {hi}]",
                    )
                )

    if row_count == 0:
        issues.append(AuditIssue(file=label, line=1, rule="EMPTY_TSV", message="TSV has header only (0 rows)"))

    return issues


ROUND_VERDICT_RANK: dict[str, int] = {
    "ACCEPTED": 0,
    "NEEDS_FIX": 1,
    "ROUND_FAILED": 2,
    "ASSAY_INVALID": 3,
}

def _elevate_verdict(current: str, candidate: str) -> str:
    return candidate if ROUND_VERDICT_RANK.get(candidate, 0) > ROUND_VERDICT_RANK.get(current, 0) else current


def _parse_optional_float(row: dict[str, str], *cols: str) -> tuple[str | None, float | None]:
    for col in cols:
        if col in row:
            raw = (row.get(col) or "").strip()
            if not raw or raw.upper() in ("NA", "N/A", "NONE", "NAN"):
                continue
            try:
                return col, float(raw)
            except ValueError:
                continue
    return None, None


def _parse_optional_int(row: dict[str, str], *cols: str) -> tuple[str | None, int | None]:
    col, val = _parse_optional_float(row, *cols)
    if col is None or val is None:
        return None, None
    return col, int(round(val))


def _parse_optional_bool(row: dict[str, str], *cols: str) -> tuple[str | None, bool | None]:
    for col in cols:
        if col in row:
            raw = (row.get(col) or "").strip().lower()
            if not raw or raw in ("na", "n/a", "none", "nan"):
                continue
            if raw in ("true", "1", "yes", "pass"):
                return col, True
            if raw in ("false", "0", "no", "fail"):
                return col, False
    return None, None


def _row_identity(row: dict[str, str], row_idx: int) -> str:
    for col in ("design_id", "cand_id", "name", "calibration_id", "binder_id", "source_id"):
        val = (row.get(col) or "").strip()
        if val:
            return val
    return f"row_{row_idx}"


def check_round_tsv(
    path: pathlib.Path,
    round_profile: str = "auto",
    min_pass_count: int = 1,
) -> tuple[str, list[AuditIssue], dict[str, Any]]:
    """Generic round-summary TSV gate: existence, emptiness, privacy hygiene.

    Biophysical per-profile circuit breakers are project-specific: a project plugin supplies them
    via `PluginRegistry.set_round_checker` (which then replaces this function in `run_audit`).
    """
    label = str(path)
    if not path.is_file():
        issue = AuditIssue(file=label, line=1, rule="FILE_NOT_FOUND", message="round summary TSV does not exist")
        return "ROUND_FAILED", [issue], {"profile": round_profile, "total_rows": 0, "passing_candidates": 0}

    text = path.read_text(encoding="utf-8")
    issues: list[AuditIssue] = scan_privacy_text(text, path)
    verdict = "NEEDS_FIX" if issues else "ACCEPTED"

    lines = text.splitlines()
    if not lines:
        issues.append(AuditIssue(file=label, line=1, rule="EMPTY_TSV", message="round summary TSV is empty"))
        return "ROUND_FAILED", issues, {"profile": round_profile, "total_rows": 0, "passing_candidates": 0}

    rows = list(csv.DictReader(lines, delimiter="\t"))
    if not rows:
        issues.append(AuditIssue(file=label, line=1, rule="EMPTY_TSV", message="round summary TSV has 0 data rows"))
        return "ROUND_FAILED", issues, {"profile": round_profile, "total_rows": 0, "passing_candidates": 0}

    stats = {"file": label, "profile": round_profile, "total_rows": len(rows), "verdict": verdict}
    return verdict, issues, stats


class PluginRegistry:
    """Hook surface handed to project plugins: `register(registry)` in `.agents/audit_plugins/*.py`.

    registry.core                         this module (AuditIssue, scan_privacy_text, _parse_optional_*, ...)
    registry.add_privacy_pattern(regex)   extra case-insensitive PRIVACY_MS_LEAK pattern
    registry.add_round_profile(name)      extra --profile/--round-type choice for --check-round
    registry.set_round_checker(fn)        fn(path, round_profile, min_pass_count) -> (verdict, issues, stats)
    registry.add_sequence_cli_options(fn) fn(parser) adds project flags next to the --check-sequences flags
    registry.add_pro_waiver(fn)           fn(args, row, name, seq, pro_count) -> None (n/a) | "" (waived) | message
    registry.constants                    free-form dict for plugin-to-plugin sharing
    """

    def __init__(self, core_module: Any) -> None:
        self.core = core_module
        self.plugins: list[str] = []
        self.round_profiles: list[str] = []
        self.round_checker: Callable[..., Any] | None = None
        self.sequence_cli_hooks: list[Callable[[argparse.ArgumentParser], None]] = []
        self.pro_waivers: list[Callable[..., str | None]] = []
        self.constants: dict[str, Any] = {}

    def add_privacy_pattern(self, pattern: str) -> None:
        global MS_STANDARD_RE
        MS_STANDARD_RE = re.compile(MS_STANDARD_RE.pattern + "|" + pattern, re.IGNORECASE)

    def add_round_profile(self, name: str) -> None:
        if name not in self.round_profiles:
            self.round_profiles.append(name)

    def set_round_checker(self, fn: Callable[..., Any]) -> None:
        self.round_checker = fn

    def add_sequence_cli_options(self, fn: Callable[[argparse.ArgumentParser], None]) -> None:
        self.sequence_cli_hooks.append(fn)

    def add_pro_waiver(self, fn: Callable[..., str | None]) -> None:
        self.pro_waivers.append(fn)


REGISTRY = PluginRegistry(sys.modules[__name__])


def _git_root(start: pathlib.Path) -> pathlib.Path | None:
    for cand in (start, *start.parents):
        if (cand / ".git").exists():
            return cand
    return None


def discover_plugin_files(argv: list[str]) -> list[pathlib.Path]:
    """Return `.agents/audit_plugins/*.py` found walking up from CWD and from each existing path in argv."""
    starts: list[pathlib.Path] = [pathlib.Path.cwd().resolve()]
    for tok in argv:
        if tok.startswith("-"):
            continue
        try:
            p = pathlib.Path(tok).resolve()
        except (OSError, RuntimeError):
            continue
        if p.exists():
            starts.append(p if p.is_dir() else p.parent)
    found: list[pathlib.Path] = []
    for start in starts:
        root = _git_root(start)
        chain = [start]
        if root is not None:
            chain = [d for d in (start, *start.parents) if d == root or root in d.parents]
        for d in chain:
            plug_dir = d / ".agents" / "audit_plugins"
            if plug_dir.is_dir():
                for f in sorted(plug_dir.glob("*.py")):
                    if not f.name.startswith("_") and f not in found:
                        found.append(f)
    return found


def load_plugins(argv: list[str]) -> list[str]:
    """Pre-parse --plugin/--no-plugins, import plugin files, call register(REGISTRY). Fails loudly (exit 2)."""
    pre = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    pre.add_argument("--plugin", action="append", default=[], type=pathlib.Path)
    pre.add_argument("--no-plugins", action="store_true")
    known, rest = pre.parse_known_args(argv)
    files: list[pathlib.Path] = [] if known.no_plugins else discover_plugin_files(rest)
    for extra in known.plugin:
        if extra.resolve() not in files:
            files.append(extra.resolve())
    for idx, f in enumerate(files):
        try:
            spec = importlib.util.spec_from_file_location(f"argon_audit_plugin_{idx}_{f.stem}", f)
            if spec is None or spec.loader is None:
                raise ImportError("cannot build import spec")
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            mod.register(REGISTRY)
        except Exception as exc:  # noqa: BLE001 - a broken plugin must never silently weaken an audit
            print(f"argon_audit: plugin {f} failed to load: {exc!r}", file=sys.stderr)
            raise SystemExit(2)
        REGISTRY.plugins.append(str(f))
    return REGISTRY.plugins


def build_parser() -> argparse.ArgumentParser:
    """Configure CLI argument parser for Argon multi-gate audits."""
    parser = argparse.ArgumentParser(
        prog="argon_audit.py",
        description="Argon read-only automated quality, biological constraint, and privacy auditor.",
    )
    parser.add_argument(
        "--check-html",
        nargs="+",
        type=pathlib.Path,
        default=[],
        metavar="HTML",
        help="Validate HTML5 tag balance, 0 external CDN links in src/href/CSS, and 0 privacy leaks.",
    )
    parser.add_argument(
        "--check-sequences",
        nargs="+",
        type=pathlib.Path,
        default=[],
        metavar="TSV",
        help="Enforce 0 Cys globally, 0 Pro on non-RFD4-* rows, and optional 0 N-X-S/T sequons.",
    )
    parser.add_argument(
        "--seq-col",
        default="sequence",
        help="Sequence column name for --check-sequences (default: sequence).",
    )
    parser.add_argument(
        "--name-col",
        default="name",
        help="Candidate name column for --check-sequences / --check-metrics (default: name).",
    )
    parser.add_argument(
        "--forbid-sequon",
        action="store_true",
        help="Disallow N-X-S/T (X != P) glycosylation sequons in --check-sequences.",
    )
    parser.add_argument(
        "--exempt-rfd4-sequon",
        "--allow-rfd4-sequon",
        dest="exempt_rfd4_sequon",
        action="store_true",
        help="Exempt explicitly labeled RFD4-* / rfd4raw_* rows when --forbid-sequon is enabled.",
    )
    for _hook in REGISTRY.sequence_cli_hooks:
        _hook(parser)
    parser.add_argument(
        "--check-metrics",
        nargs="+",
        type=pathlib.Path,
        default=[],
        metavar="TSV",
        help="Validate summary/handover metrics TSV structure, value bounds, and privacy hygiene.",
    )
    parser.add_argument(
        "--check-privacy",
        nargs="+",
        type=pathlib.Path,
        default=[],
        metavar="PATH",
        help="Scan files or directories for IPv4 leaks, /tmp misuse in scripts/design/, or MS_STANDARD leaks.",
    )
    parser.add_argument(
        "--check-round",
        nargs="+",
        type=pathlib.Path,
        default=[],
        metavar="TSV",
        help="Run Mandatory Per-Small-Round Biophysical Circuit Breaker on round summary TSV(s).",
    )
    parser.add_argument(
        "--profile",
        "--round-type",
        dest="round_profile",
        choices=["auto", *REGISTRY.round_profiles],
        default="auto",
        help="Biophysical round profile for --check-round (default: auto).",
    )
    parser.add_argument(
        "--min-pass-count",
        type=int,
        default=1,
        help="Minimum passing non-control candidates required by --check-round (default: 1).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit machine-readable JSON audit summary to stdout.",
    )
    parser.add_argument("--plugin", action="append", default=[], type=pathlib.Path, help=argparse.SUPPRESS)
    parser.add_argument("--no-plugins", action="store_true", help=argparse.SUPPRESS)
    return parser


def run_audit(args: argparse.Namespace) -> tuple[str, int, list[AuditIssue]]:
    """Execute all requested audit gates and return (verdict, checked_files, issues)."""
    issues: list[AuditIssue] = []
    checked_files = 0
    verdict = "ACCEPTED"

    for html_path in args.check_html:
        checked_files += 1
        h_issues = check_html_file(html_path)
        issues.extend(h_issues)
        if h_issues:
            verdict = _elevate_verdict(verdict, "NEEDS_FIX")

    for seq_tsv in args.check_sequences:
        checked_files += 1
        s_issues = check_sequences_tsv(
            seq_tsv,
            seq_col=args.seq_col,
            name_col=args.name_col,
            forbid_sequon=args.forbid_sequon,
            exempt_rfd4_sequon=args.exempt_rfd4_sequon,
            pro_waivers=tuple(
                (lambda row, name, seq, n, _w=w: _w(args, row, name, seq, n)) for w in REGISTRY.pro_waivers
            ),
        )
        issues.extend(s_issues)
        if s_issues:
            verdict = _elevate_verdict(verdict, "NEEDS_FIX")

    for met_tsv in args.check_metrics:
        checked_files += 1
        m_issues = check_metrics_tsv(met_tsv, name_col=args.name_col)
        issues.extend(m_issues)
        if m_issues:
            verdict = _elevate_verdict(verdict, "NEEDS_FIX")

    if args.check_privacy:
        priv_issues, priv_count = check_privacy_paths(args.check_privacy)
        checked_files += priv_count
        issues.extend(priv_issues)
        if priv_issues:
            verdict = _elevate_verdict(verdict, "NEEDS_FIX")

    round_fn = REGISTRY.round_checker or check_round_tsv
    for round_tsv in getattr(args, "check_round", []) or []:
        checked_files += 1
        r_verdict, r_issues, _ = round_fn(
            round_tsv,
            round_profile=str(getattr(args, "round_profile", "auto") or "auto"),
            min_pass_count=int(getattr(args, "min_pass_count", 1)),
        )
        issues.extend(r_issues)
        verdict = _elevate_verdict(verdict, r_verdict)

    if issues and verdict == "ACCEPTED":
        verdict = "NEEDS_FIX"
    return verdict, checked_files, issues


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint returning 0 (ACCEPTED), 1 (NEEDS_FIX), 2 (ROUND_FAILED or usage), 3 (ASSAY_INVALID)."""
    load_plugins(list(sys.argv[1:] if argv is None else argv))
    parser = build_parser()
    args = parser.parse_args(argv)

    if not (args.check_html or args.check_sequences or args.check_metrics or args.check_privacy or args.check_round):
        parser.error(
            "at least one check flag is required "
            "(--check-html, --check-sequences, --check-metrics, --check-privacy, --check-round)"
        )

    verdict, checked_files, issues = run_audit(args)

    if args.json:
        payload = {
            "verdict": verdict,
            "checked_files": checked_files,
            "issue_count": len(issues),
            "issues": [asdict(item) for item in issues],
        }
        print(json.dumps(payload, indent=2))
    else:
        print(f"VERDICT: {verdict} (checked_files={checked_files}, issues={len(issues)})")
        for item in issues:
            print(f"  - {item.file}:{item.line} [{item.rule}] {item.message}")

    return ROUND_VERDICT_RANK.get(verdict, 1)


if __name__ == "__main__":
    sys.exit(main())
