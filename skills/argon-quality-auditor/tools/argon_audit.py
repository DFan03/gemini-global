#!/usr/bin/env python3
"""Argon Automated Multi-Gate Auditor (HTML offline/DOM, Binder Sequences, Metrics TSV & Privacy).

Pure Python 3.10+ stdlib CLI used by Ar · Argon (~/.gemini/skills/argon-quality-auditor/) and He · Helium.
Exits 0 (ACCEPTED) when all requested checks pass with zero defects, or 1 (NEEDS_FIX) otherwise.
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
from typing import Any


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
WT_LECTIN_EXEMPT_PREFIXES: tuple[str, ...] = ("WT_LECTIN-", "WT_LECTIN_")
# Human Gal-3C C173S (PDB 9GF1, LGALS3 113-250, 138 aa, 0 Cys, exact 9 native Pro)
GAL3C_C173S_SEQ: str = (
    "LIVPYNLPLPGGVVPRMLITILGTVKPNANRIALDFQRGNDVAFHFNPRFENENNRRVIV"
    "SNTKLDNNWGREERQSVFPFESGKPFKIQVLVEPDHFKVAVNDAHLLQYNHRVKKLNEIS"
    "KLGISGDIDLTSASYTMI"
)
GAL3C_C173S_R186S_SEQ: str = GAL3C_C173S_SEQ[:73] + "S" + GAL3C_C173S_SEQ[74:]
GAL3C_C173S_7A_SEQ: str = "".join(
    "A" if idx in (44, 46, 48, 61, 68, 71, 73) else ch
    for idx, ch in enumerate(GAL3C_C173S_SEQ)
)
GAL3C_ALLOWED_SPANS: tuple[str, ...] = (
    GAL3C_C173S_SEQ,
    GAL3C_C173S_R186S_SEQ,
    GAL3C_C173S_7A_SEQ,
)
GAL3C_ALLOWED_CORES: tuple[str, ...] = tuple(s[3:135] for s in GAL3C_ALLOWED_SPANS)
GAL3C_NATIVE_PRO_IDX0: tuple[int, ...] = (3, 7, 9, 14, 26, 47, 78, 84, 93)
GAL3C_CORE_PRO_IDX0: tuple[int, ...] = tuple(i - 3 for i in GAL3C_NATIVE_PRO_IDX0)  # (0, 4, 6, 11, 23, 44, 75, 81, 90)
GAL3C_CANONICAL_7_POCKET_IDX0: tuple[int, ...] = (44, 46, 48, 61, 68, 71, 73)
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
    r"\bMS_STANDARD(?:\.md)?\b|\bms_data_incoming\b|factorC/ms",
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


def _is_wt_lectin_prefixed(row: dict[str, str], name_val: str) -> bool:
    """Return True if row is explicitly prefixed `WT_LECTIN-*` / `WT_LECTIN_*`."""
    candidates = [
        name_val.strip(),
        (row.get("design_id") or "").strip(),
        (row.get("binder_id") or "").strip(),
    ]
    return any(val.startswith(WT_LECTIN_EXEMPT_PREFIXES) for val in candidates if val)


def _validate_wt_lectin_native_pro(row: dict[str, str], name_val: str, raw_seq: str) -> tuple[bool, str]:
    """Verify exact 9 native Gal3C Prolines strictly inside the WT Gal3C span/locked 132-aa core (0 Pro on M2 + linker + junctions)."""
    if not _is_wt_lectin_prefixed(row, name_val):
        return False, "not explicitly prefixed WT_LECTIN-*"
    expected_pro: set[int] | None = None
    for gal3c_span in GAL3C_ALLOWED_SPANS:
        idx = raw_seq.find(gal3c_span)
        if idx >= 0:
            expected_pro = {idx + i for i in GAL3C_NATIVE_PRO_IDX0}
            break
    if expected_pro is None:
        for gal3c_core in GAL3C_ALLOWED_CORES:
            c_idx = raw_seq.find(gal3c_core)
            if c_idx >= 3 and (c_idx + len(gal3c_core) + 3) <= len(raw_seq):
                expected_pro = {c_idx + i for i in GAL3C_CORE_PRO_IDX0}
                break
    if expected_pro is None:
        mod_role = (row.get("module_role") or "").strip().upper()
        seq_track = (row.get("sequence_track") or "").strip().lower()
        is_de_m1a_row = len(raw_seq) == len(GAL3C_C173S_SEQ) and (
            mod_role == "M1_DE_M1A" or seq_track in ("wt_lectin_de_m1a", "wt_lectin_7a_ctl")
        )
        if is_de_m1a_row:
            is_ctl_row = (
                (row.get("is_ctl") or "").strip() == "1"
                or seq_track == "wt_lectin_7a_ctl"
                or (row.get("control_type") or "").strip().lower() == "gal3c_7a_ctl"
                or "7a_ctl" in name_val.strip().lower()
                or "7a_ctl" in (row.get("design_id") or "").strip().lower()
            )
            if not is_ctl_row:
                bad_pocket = [
                    f"{GAL3C_C173S_SEQ[i]}{i + 1}{raw_seq[i]}"
                    for i in GAL3C_CANONICAL_7_POCKET_IDX0
                    if raw_seq[i] != GAL3C_C173S_SEQ[i]
                ]
                if bad_pocket:
                    return False, f"canonical 7 Gal3C pocket residue(s) mutated: {','.join(bad_pocket)}"
            expected_pro = set(GAL3C_NATIVE_PRO_IDX0)
    if expected_pro is None and len(raw_seq) > len(GAL3C_C173S_SEQ):
        _, m1_s = _parse_optional_int(row, "m1_start")
        _, m1_e = _parse_optional_int(row, "m1_end")
        if (
            m1_s is not None
            and m1_e is not None
            and m1_s >= 1
            and m1_e <= len(raw_seq)
            and (m1_e - m1_s + 1) == len(GAL3C_C173S_SEQ)
        ):
            m1_s0 = m1_s - 1
            ctrl_l = (row.get("control_type") or "").strip().lower()
            is_ctl_row = (
                (row.get("is_ctl") or "").strip() == "1"
                or (row.get("is_gal3c_7a_ctl") or "").strip() == "1"
                or "7a" in name_val.strip().lower()
                or "7a" in (row.get("design_id") or "").strip().lower()
                or "7a" in ctrl_l
                or ctrl_l in ("arm_ablation_m1", "double_null_ctl", "gal3c_7a_ctl")
            )
            if not is_ctl_row:
                bad_pocket = [
                    f"{GAL3C_C173S_SEQ[i]}{i + 1}{raw_seq[m1_s0 + i]}"
                    for i in GAL3C_CANONICAL_7_POCKET_IDX0
                    if raw_seq[m1_s0 + i] != GAL3C_C173S_SEQ[i]
                ]
                if bad_pocket:
                    return False, f"canonical 7 Gal3C pocket residue(s) mutated in M1 span: {','.join(bad_pocket)}"
            expected_pro = {m1_s0 + i for i in GAL3C_NATIVE_PRO_IDX0}
    if expected_pro is None:
        return False, "does not contain intact 138-aa Gal3C-C173S or locked 132-aa Gal3C core (WT / R186S / 7A_ctl)"
    actual_pro = {i for i, ch in enumerate(raw_seq) if ch == "P"}
    if actual_pro != expected_pro:
        extra = sorted(actual_pro - expected_pro)
        missing = sorted(expected_pro - actual_pro)
        return (
            False,
            f"Proline positions do not match exact 9 native Gal3C Prolines "
            f"(count={len(actual_pro)}, extra_idx0={extra}, missing_idx0={missing})",
        )
    for col_name in ("m2_pro_cnt", "linker_pro_cnt"):
        _, col_val = _parse_optional_int(row, col_name)
        if col_val is not None and col_val > 0:
            return False, f"{col_name}={col_val}>0 (0 Pro required on M2 + linker)"
    return True, ""


def check_sequences_tsv(
    path: pathlib.Path,
    seq_col: str = "sequence",
    name_col: str = "name",
    forbid_sequon: bool = False,
    exempt_rfd4_sequon: bool = False,
    allow_wt_lectin_pro: bool = False,
) -> list[AuditIssue]:
    """Enforce 0 Cys globally, 0 Pro on non-RFD4-* rows (or exact 9 native Gal3C Pros with `--allow-wt-lectin-pro`), and optional 0 N-X-S/T sequons."""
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
            if allow_wt_lectin_pro:
                wt_ok, wt_reason = _validate_wt_lectin_native_pro(row, raw_name, raw_seq)
                if not wt_ok:
                    issues.append(
                        AuditIssue(
                            file=label,
                            line=row_idx,
                            rule="PRO_VIOLATION",
                            message=(
                                f"{raw_name}: contains {pro_count} Pro residue(s) failing WT_LECTIN-* native "
                                f"Gal3C 9-Pro waiver ({wt_reason})"
                            ),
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

POS_CTRL_TOKENS: tuple[str, ...] = ("wt_lectin", "wt_gal3c", "benchmark", "pos_ctrl")
NEG_CTRL_TOKENS: tuple[str, ...] = ("r186s", "r5_ctl", "scrambled")
CONTROL_TYPE_NEG_VALUES: frozenset[str] = frozenset(
    {"double_null_ctl", "arm_ablation_m1", "arm_ablation_m2"}
)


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


def _classify_round_row(row: dict[str, str], *, profile: str = "auto") -> tuple[bool, bool, bool]:
    """Return `(is_pos_ctrl, is_neg_ctrl, is_ref_row)` for a round summary row."""
    is_ctrl_col = (row.get("is_control") or "").strip().lower()
    ctrl_role = (row.get("control_role") or "").strip().lower()
    if is_ctrl_col in ("1", "true", "yes") or ctrl_role in ("pos_ctl", "pos", "positive", "neg_ctl", "neg", "negative"):
        if ctrl_role in ("pos_ctl", "pos", "positive"):
            return True, False, False
        if ctrl_role in ("neg_ctl", "neg", "negative"):
            return False, True, False

    vals = [
        (row.get(col) or "").strip().lower()
        for col in ("design_id", "cand_id", "name", "binder_id", "source_id", "calibration_id", "parent_wt_id")
        if (row.get(col) or "").strip()
    ]
    is_ctl_flag = (row.get("is_ctl") or "").strip() == "1"
    ctrl_type = (row.get("control_type") or "").strip().lower()
    is_neg = (
        is_ctl_flag
        or (ctrl_type in CONTROL_TYPE_NEG_VALUES)
        or any(
            any(tok in v for tok in NEG_CTRL_TOKENS) or v.endswith("_ctl") or "_ctl_" in v
            for v in vals
        )
    )
    seq_track = (row.get("sequence_track") or "").strip().lower()
    mod_role = (row.get("module_role") or "").strip().upper()
    if mod_role == "M1_DE_M1A" or seq_track == "wt_lectin_de_m1a":
        if ctrl_type == "wt_baseline":
            return True, False, False
        if ctrl_type == "gal3c_7a_ctl" or is_ctl_flag:
            return False, True, False
        return False, False, False
    is_wt_lectin_fusion_cand = (
        profile == "linked_fusion"
        and (not is_neg)
        and (seq_track == "wt_lectin_fusion" or mod_role == "FUSION_BATCH1")
    )
    is_pos = (
        (not is_neg)
        and (not is_wt_lectin_fusion_cand)
        and any(any(tok in v for tok in POS_CTRL_TOKENS) for v in vals)
    )
    fold_id = (row.get("fold_id") or "").strip().lower()
    did = (row.get("design_id") or "").strip().lower()
    is_ref = (not is_pos and not is_neg) and (
        fold_id.endswith("_ref") or fold_id == "ref" or did.endswith("_ref")
    )
    return is_pos, is_neg, is_ref


def _detect_round_profile(fieldnames: list[str]) -> str:
    fset = set(fieldnames)
    if "is_control" in fset and "control_role" in fset and ("stage0_pass" in fset or "panel_pass" in fset):
        return "wave16"
    if (
        "dual_iptm" in fset
        or "dual_iptm_mean" in fset
        or "dual_prot_ipTM" in fset
        or "dual_engagement_ok" in fset
        or ("m2_sushi4_c45" in fset and "m1_n624_gly_c45" in fset)
    ):
        return "linked_fusion"
    if "sushi4_ipTM" in fset or "lccl_s4_bare_ipTM" in fset or "m2_v3b_pass" in fset or "m2_sushi5c_c45" in fset:
        return "m2_anchor"
    if "binds_glyco_ok" in fset or "sugar_graft_rmsd" in fset:
        return "whole_enzyme_check"
    if "de_m1a_pass" in fset or "a3g3f_glyco_ipTM" in fset:
        return "m1_pocket"
    if "pocket_overlap" in fset or "f_bur_distal" in fset:
        return "m1_pocket"
    if "m2_sushi4_c45" in fset or "rg_norm" in fset or "globularity_ok" in fset:
        return "m2_anchor"
    if "arm2_a3g3f_glyco_ipTM_mean" in fset or "pos_ipTM" in fset or "pos_ipTM_mean" in fset:
        return "m1_pocket"
    return "m1_pocket"


def check_round_tsv(
    path: pathlib.Path,
    round_profile: str = "auto",
    min_pass_count: int = 1,
) -> tuple[str, list[AuditIssue], dict[str, Any]]:
    """Run Mandatory Per-Small-Round Biophysical Circuit Breaker on a round summary TSV.

    Returns `(verdict, issues, stats)` where verdict is one of:
      `ASSAY_INVALID` (exit 3) > `ROUND_FAILED` (exit 2) > `NEEDS_FIX` (exit 1) > `ACCEPTED` (exit 0).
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

    reader = csv.DictReader(lines, delimiter="\t")
    fieldnames = list(reader.fieldnames or [])
    fset = set(fieldnames)
    profile = _detect_round_profile(fieldnames) if round_profile == "auto" else round_profile
    rows = list(reader)
    if not rows:
        issues.append(AuditIssue(file=label, line=1, rule="EMPTY_TSV", message="round summary TSV has 0 data rows"))
        return "ROUND_FAILED", issues, {"profile": profile, "total_rows": 0, "passing_candidates": 0}

    is_map_table = (profile == "whole_enzyme_check") and ("sugar_graft_rmsd" in fset) and ("glyco_ipTM" not in fset)

    pos_ctrl_rows = 0
    neg_ctrl_rows = 0
    cand_rows_nonref: list[tuple[int, str, dict[str, str]]] = []
    fold_fail_count = 0
    passing_candidates = 0

    for row_idx, row in enumerate(rows, start=2):
        rname = _row_identity(row, row_idx)
        is_pos, is_neg, is_ref = _classify_round_row(row, profile=profile)

        # (a) ASSAY_INVALID: positive & negative controls
        if is_pos:
            pos_ctrl_rows += 1
            pos_fail_reasons: list[str] = []
            if profile == "wave16":
                if "stage0_pass" in fset:
                    _, s0_ok = _parse_optional_bool(row, "stage0_pass")
                    status_u = (row.get("status") or "").strip().upper()
                    if s0_ok is False or s0_ok is None or status_u in ("FAIL", "UNMEASURABLE"):
                        pos_fail_reasons.append(f"stage0_pass={row.get('stage0_pass')!r}(status={status_u or 'NA'})")
                if "panel_pass" in fset:
                    _, p_ok = _parse_optional_bool(row, "panel_pass")
                    _, pos_ok = _parse_optional_bool(row, "pos_pass")
                    if p_ok is False or p_ok is None:
                        pos_fail_reasons.append(f"panel_pass={row.get('panel_pass')!r}")
                    if pos_ok is False:
                        pos_fail_reasons.append(f"pos_pass={row.get('pos_pass')!r}")
            elif profile == "whole_enzyme_check":
                if not is_map_table:
                    _, g_ip = _parse_optional_float(row, "glyco_ipTM")
                    _, b_plddt = _parse_optional_float(row, "binder_pLDDT")
                    if g_ip is not None and g_ip < 0.40:
                        pos_fail_reasons.append(f"glyco_ipTM={g_ip:.4f}<0.40")
                    if b_plddt is not None and b_plddt < 70.0:
                        pos_fail_reasons.append(f"binder_pLDDT={b_plddt:.2f}<70")
            else:
                g_col, g_ip = _parse_optional_float(row, "glyco_ipTM", "arm2_a3g3f_glyco_ipTM_mean", "a3g3f_glyco_ipTM")
                _, g_min = _parse_optional_float(row, "glyco_3seed_min_ipTM")
                _, p_ip = _parse_optional_float(row, "pos_ipTM", "pos_ipTM_mean")
                _, b_plddt = _parse_optional_float(row, "binder_pLDDT")
                _, a_plddt = _parse_optional_float(row, "apo_pLDDT")
                if g_ip is not None and g_ip < 0.40:
                    pos_fail_reasons.append(f"{g_col}={g_ip:.4f}<0.40")
                if g_min is not None and g_min < 0.40:
                    pos_fail_reasons.append(f"glyco_3seed_min_ipTM={g_min:.4f}<0.40")
                if p_ip is not None and p_ip < 0.65:
                    pos_fail_reasons.append(f"pos_ipTM={p_ip:.4f}<0.65")
                if b_plddt is not None and b_plddt < 70.0:
                    pos_fail_reasons.append(f"binder_pLDDT={b_plddt:.2f}<70")
                if a_plddt is not None and a_plddt < 70.0 and profile != "linked_fusion":
                    pos_fail_reasons.append(f"apo_pLDDT={a_plddt:.2f}<70")
            if pos_fail_reasons:
                issues.append(
                    AuditIssue(
                        file=label,
                        line=row_idx,
                        rule="ASSAY_INVALID",
                        message=f"positive control {rname} failed ({', '.join(pos_fail_reasons)})",
                    )
                )
                verdict = _elevate_verdict(verdict, "ASSAY_INVALID")
            continue

        if is_neg:
            neg_ctrl_rows += 1
            neg_fail_reasons: list[str] = []
            ctrl_type = (row.get("control_type") or "").strip().lower()
            _, d_ok = _parse_optional_int(row, "dual_engagement_ok")
            _, b_ok = _parse_optional_int(row, "binds_glyco_ok")
            _, m1_gly_v = _parse_optional_int(row, "m1_n624_gly_c45", "m1_n624_gly_c45_mean")
            _, _s4_v = _parse_optional_int(row, "m2_sushi4_c45", "m2_sushi4_c45_mean")
            _, _s5_v = _parse_optional_int(row, "m2_sushi5c_c45", "m2_sushi5c_c45_mean")
            _, _bare_prot_ip = _parse_optional_float(row, "bare_prot_ipTM")
            m2_bridge_leaked = False
            m2_leak_msg = ""
            if _s4_v is not None and _s5_v is not None:
                if _s4_v >= 10 and _s5_v >= 6:
                    m2_bridge_leaked = True
                    m2_leak_msg = f"m2_sushi4_c45={_s4_v}>=10 & m2_sushi5c_c45={_s5_v}>=6"
            elif _bare_prot_ip is not None and _bare_prot_ip >= 0.35:
                m2_bridge_leaked = True
                m2_leak_msg = f"bare_prot_ipTM={_bare_prot_ip:.4f}>=0.35"

            if profile == "wave16":
                if "stage0_pass" in fset:
                    _, s0_ok = _parse_optional_bool(row, "stage0_pass")
                    status_u = (row.get("status") or "").strip().upper()
                    if s0_ok is True or status_u == "PASS":
                        neg_fail_reasons.append(f"stage0_pass={row.get('stage0_pass')!r}(status={status_u or 'NA'})")
                if "panel_pass" in fset:
                    _, p_ok = _parse_optional_bool(row, "panel_pass")
                    _, pos_ok = _parse_optional_bool(row, "pos_pass")
                    if p_ok is True:
                        neg_fail_reasons.append("panel_pass==True")
                    if pos_ok is True:
                        neg_fail_reasons.append("pos_pass==True")
            elif profile == "linked_fusion" and ctrl_type in CONTROL_TYPE_NEG_VALUES:
                if d_ok is not None and d_ok == 1:
                    neg_fail_reasons.append("dual_engagement_ok==1")
                if ctrl_type == "double_null_ctl":
                    ip_col, neg_ip = _parse_optional_float(
                        row, "dual_iptm", "dual_iptm_mean", "glyco_ipTM"
                    )
                    if neg_ip is not None and neg_ip >= 0.35:
                        neg_fail_reasons.append(f"{ip_col}={neg_ip:.4f}>=0.35")
                    if m1_gly_v is not None and m1_gly_v > 0:
                        neg_fail_reasons.append(f"m1_n624_gly_c45={m1_gly_v}>0")
                    if m2_bridge_leaked:
                        neg_fail_reasons.append(m2_leak_msg)
                    if b_ok is not None and b_ok == 1:
                        neg_fail_reasons.append("binds_glyco_ok==1")
                elif ctrl_type == "arm_ablation_m1":
                    if m1_gly_v is not None and m1_gly_v > 0:
                        neg_fail_reasons.append(f"m1_n624_gly_c45={m1_gly_v}>0")
                elif ctrl_type == "arm_ablation_m2":
                    if m2_bridge_leaked:
                        neg_fail_reasons.append(m2_leak_msg)
            elif profile == "m2_anchor":
                for col_name in (
                    "primary_ipTM",
                    "ctld_comp_ipTM",
                    "glyco_3seed_mean_ipTM",
                    "glyco_s1_ipTM",
                    "lccl_s4_bare_ipTM",
                    "sushi4_ipTM",
                    "lccl_s4_a3g3f_3seed_mean_ipTM",
                    "lccl_s4_a3g3f_ipTM",
                    "arm2_binder_vs_target_iptm",
                    "glyco_ipTM",
                ):
                    c_hit, c_val = _parse_optional_float(row, col_name)
                    if c_hit is not None and c_val is not None and c_val >= 0.35:
                        neg_fail_reasons.append(f"{c_hit}={c_val:.4f}>=0.35")
                if d_ok is not None and d_ok == 1:
                    neg_fail_reasons.append("dual_engagement_ok==1")
                if b_ok is not None and b_ok == 1:
                    neg_fail_reasons.append("binds_glyco_ok==1")
            else:
                for col_name in (
                    "dual_iptm",
                    "dual_iptm_mean",
                    "glyco_ipTM",
                    "a3g3f_glyco_ipTM",
                    "glyco_3seed_mean_ipTM",
                    "glyco_3seed_min_ipTM",
                    "pos_ipTM",
                    "pos_ipTM_mean",
                    "sushi4_ipTM",
                    "arm2_a3g3f_glyco_ipTM_mean",
                ):
                    c_hit, c_val = _parse_optional_float(row, col_name)
                    if c_hit is not None and c_val is not None and c_val >= 0.35:
                        neg_fail_reasons.append(f"{c_hit}={c_val:.4f}>=0.35")
                if d_ok is not None and d_ok == 1:
                    neg_fail_reasons.append("dual_engagement_ok==1")
                if b_ok is not None and b_ok == 1:
                    neg_fail_reasons.append("binds_glyco_ok==1")
            if neg_fail_reasons:
                issues.append(
                    AuditIssue(
                        file=label,
                        line=row_idx,
                        rule="ASSAY_INVALID",
                        message=f"negative control {rname} passed unexpectedly ({', '.join(neg_fail_reasons)})",
                    )
                )
                verdict = _elevate_verdict(verdict, "ASSAY_INVALID")
            continue

        # Candidate / non-control row checks
        if not is_ref:
            cand_rows_nonref.append((row_idx, rname, row))

        # (b) FOLD_ROD_OR_UNFOLDED / ROD_COLLAPSE
        fold_reasons: list[str] = []
        _, glob_ok = _parse_optional_int(row, "globularity_ok")
        _, rg_norm = _parse_optional_float(row, "rg_norm")
        _, max_hlx = _parse_optional_float(row, "max_single_helix_frac")
        _, apo_plddt = _parse_optional_float(row, "apo_pLDDT")
        _, apo_mon_ok = _parse_optional_int(row, "apo_monomer_ok")
        if profile != "linked_fusion":
            if glob_ok is not None and glob_ok == 0:
                fold_reasons.append("globularity_ok==0")
            if rg_norm is not None and rg_norm > 2.70:
                fold_reasons.append(f"rg_norm={rg_norm:.2f}>2.70")
        if max_hlx is not None and max_hlx > 0.55:
            fold_reasons.append(f"max_single_helix_frac={max_hlx:.2f}>0.55")
        if apo_plddt is not None and apo_plddt < 75.0:
            fold_reasons.append(f"apo_pLDDT={apo_plddt:.2f}<75")
        if apo_mon_ok is not None and apo_mon_ok == 0:
            fold_reasons.append("apo_monomer_ok==0")
        if fold_reasons:
            if not is_ref:
                fold_fail_count += 1
            issues.append(
                AuditIssue(
                    file=label,
                    line=row_idx,
                    rule="FOLD_ROD_OR_UNFOLDED",
                    message=f"{rname}: fold/globularity failure ({', '.join(fold_reasons)})",
                )
            )
            verdict = _elevate_verdict(verdict, "NEEDS_FIX")

        # (c) WHOLE_ENZYME_CLASH & ALIGNMENT_DRIFT
        _, a2_cl = _parse_optional_int(row, "arm2_graft_clash_3A", "arm2_clash_3A")
        _, fb_cl = _parse_optional_int(
            row, "full_bare_clash_3A_3seed_max", "full_bare_clash_3A_max", "full_bare_clash_3A"
        )
        _, f994_cl = _parse_optional_int(row, "full994_clash_3A")
        clash_vals = [v for v in (a2_cl, fb_cl, f994_cl) if v is not None]
        max_clash = max(clash_vals) if clash_vals else 0
        if max_clash > 25:
            issues.append(
                AuditIssue(
                    file=label,
                    line=row_idx,
                    rule="WHOLE_ENZYME_CLASH_SEVERE",
                    message=f"{rname}: severe whole-enzyme/arm2 clash (arm2={a2_cl}, full_bare={fb_cl}, full994={f994_cl}, >25)",
                )
            )
            verdict = _elevate_verdict(verdict, "NEEDS_FIX")
        elif max_clash > 0:
            issues.append(
                AuditIssue(
                    file=label,
                    line=row_idx,
                    rule="WHOLE_ENZYME_CLASH_MILD",
                    message=f"{rname}: mild whole-enzyme/arm2 clash (arm2={a2_cl}, full_bare={fb_cl}, full994={f994_cl}, <=25)",
                )
            )
            verdict = _elevate_verdict(verdict, "NEEDS_FIX")

        if is_map_table:
            _, sug_rmsd = _parse_optional_float(row, "sugar_graft_rmsd")
            _, dist_rmsd = _parse_optional_float(row, "distal_lacnac_rmsd")
            if sug_rmsd is not None and sug_rmsd > 6.0:
                issues.append(
                    AuditIssue(
                        file=label,
                        line=row_idx,
                        rule="ALIGNMENT_DRIFT",
                        message=(
                            f"{rname}: sugar_graft_rmsd={sug_rmsd:.3f}>6.0 A "
                            f"(distal_lacnac_rmsd={dist_rmsd})"
                        ),
                    )
                )
                verdict = _elevate_verdict(verdict, "NEEDS_FIX")

        # (e) Per-profile core pass evaluation on non-ref candidates
        if not is_ref:
            row_pass = True
            if profile == "m1_pocket":
                is_de_m1a_schema = ("de_m1a_pass" in fset) or ("a3g3f_glyco_ipTM" in fset)
                if is_de_m1a_schema:
                    _, de_pass = _parse_optional_int(row, "de_m1a_pass")
                    _, h_rej = _parse_optional_int(row, "hard_rejected")
                    _, g3_mean = _parse_optional_float(row, "glyco_3seed_mean_ipTM")
                    _, g3_min = _parse_optional_float(row, "glyco_3seed_min_ipTM")
                    _, bare_ip = _parse_optional_float(row, "bare_S4_ipTM")
                    _, m1_gly = _parse_optional_int(row, "m1_n624_gly_c45")
                    _, f994_ip = _parse_optional_float(row, "full994_glyco_ipTM")
                    _, f994_gly = _parse_optional_int(row, "full994_n624_gly_c45")
                    _, d_n523 = _parse_optional_int(row, "dual_n523_gly_c45")
                    _, apo_r = _parse_optional_float(row, "apo_ca_rmsd")
                    if de_pass is not None and de_pass != 1:
                        row_pass = False
                    if h_rej is not None and h_rej == 1:
                        row_pass = False
                    if g3_mean is not None and g3_mean < 0.85:
                        row_pass = False
                    if g3_min is not None and g3_min < 0.80:
                        row_pass = False
                    if bare_ip is not None and bare_ip >= 0.20:
                        row_pass = False
                    if m1_gly is not None and m1_gly < 15:
                        row_pass = False
                    if fb_cl is not None and fb_cl > 0:
                        row_pass = False
                    if f994_cl is not None and f994_cl > 0:
                        row_pass = False
                    if f994_ip is not None and f994_ip < 0.30:
                        row_pass = False
                    if f994_gly is not None and f994_gly < 25:
                        row_pass = False
                    if d_n523 is not None and d_n523 > 0:
                        row_pass = False
                    if apo_plddt is not None and apo_plddt < 80.0:
                        row_pass = False
                    if apo_r is not None and apo_r > 2.0:
                        row_pass = False
                else:
                    _, p_ip = _parse_optional_float(row, "pos_ipTM", "pos_ipTM_mean")
                    _, pok_ov = _parse_optional_float(row, "pocket_overlap")
                    _, f_bur = _parse_optional_float(row, "f_bur_distal")
                    if p_ip is not None and p_ip < 0.65:
                        row_pass = False
                    if pok_ov is not None and pok_ov < 0.60:
                        row_pass = False
                    if f_bur is not None and f_bur < 0.55:
                        row_pass = False
                    if apo_mon_ok is not None and apo_mon_ok == 0:
                        row_pass = False
                    if fb_cl is not None and fb_cl > 0:
                        row_pass = False
                    if a2_cl is not None and a2_cl > 0:
                        row_pass = False
            elif profile == "m2_anchor":
                active_arm = str(row.get("active_arm") or "").strip().upper()
                is_v3b_schema = ("m2_v3b_pass" in fset) or active_arm in ("V3B_S4S5", "V3F_LCCL")
                if is_v3b_schema:
                    _, p_ip = _parse_optional_float(row, "primary_ipTM")
                    _, c_ip = _parse_optional_float(row, "ctld_comp_ipTM")
                    _, g_mean = _parse_optional_float(row, "glyco_3seed_mean_ipTM")
                    _, g_min = _parse_optional_float(row, "glyco_3seed_min_ipTM")
                    _, ipsae_v = _parse_optional_float(row, "ipSAE", "primary_ipSAE", "glyco_ipSAE")
                    _, s4_c45 = _parse_optional_int(row, "m2_sushi4_c45")
                    _, s5c_c45 = _parse_optional_int(row, "m2_sushi5c_c45")
                    _, lccl_c45 = _parse_optional_int(row, "m2_lccl_c45")
                    _, ctld_c45 = _parse_optional_int(row, "fusion_ctld_c45_3seed_max", "fusion_ctld_c45")
                    _, gly_cl = _parse_optional_int(
                        row, "a3g3f_glycan_clash_3A_3seed_max", "a3g3f_glycan_clash_3A"
                    )
                    _, loop_cl = _parse_optional_int(
                        row, "holo_loop_clash_25A_3seed_max", "holo_loop_clash_25A"
                    )
                    _, align_r = _parse_optional_float(
                        row, "anchor_align_rmsd_3seed_max", "anchor_align_rmsd"
                    )
                    _, anc_bsa = _parse_optional_float(row, "anchor_bsa", "anchor_bsa_total")
                    _, b_pld = _parse_optional_float(row, "binder_pLDDT")
                    _, apo_r = _parse_optional_float(row, "apo_ca_rmsd")
                    _, hd_ip = _parse_optional_float(row, "homodimer_ipTM")
                    _, reg6 = _parse_optional_float(row, "reglyco_n624_accept")
                    _, reg5 = _parse_optional_float(row, "reglyco_n523_accept")
                    _, d_n624 = _parse_optional_float(row, "d_term_n624_glycent", "d_term_glycent")
                    _, d_n523 = _parse_optional_float(row, "d_term_n523_ca")
                    _, t_rasa = _parse_optional_float(row, "term_rasa_complex")
                    _, n_ss = _parse_optional_int(row, "n_ss_segments")
                    if p_ip is not None and p_ip < 0.70:
                        row_pass = False
                    if c_ip is not None and c_ip < 0.70:
                        row_pass = False
                    if g_mean is not None and g_mean < 0.70:
                        row_pass = False
                    if g_min is not None and g_min < 0.65:
                        row_pass = False
                    if ipsae_v is not None and ipsae_v < 0.35:
                        row_pass = False
                    if active_arm == "V3F_LCCL":
                        if lccl_c45 is not None and lccl_c45 < 15:
                            row_pass = False
                        if d_n624 is not None and d_n624 > 28.0:
                            row_pass = False
                        if d_n523 is not None and d_n523 < 32.0:
                            row_pass = False
                        if d_n624 is not None and d_n523 is not None and d_n624 > (d_n523 - 4.0):
                            row_pass = False
                    else:
                        if s4_c45 is not None and s4_c45 < 10:
                            row_pass = False
                        if s5c_c45 is not None and s5c_c45 < 6:
                            row_pass = False
                        if d_n624 is not None and d_n624 > 32.5:
                            row_pass = False
                        if d_n523 is not None and d_n523 < 34.0:
                            row_pass = False
                        if d_n624 is not None and d_n523 is not None and (d_n523 - d_n624) < 10.0:
                            row_pass = False
                    if t_rasa is not None and t_rasa < 0.40:
                        row_pass = False
                    if align_r is not None and align_r > 1.0:
                        row_pass = False
                    if ctld_c45 is not None and ctld_c45 > 0:
                        row_pass = False
                    if fb_cl is not None and fb_cl > 0:
                        row_pass = False
                    if gly_cl is not None and gly_cl > 0:
                        row_pass = False
                    if loop_cl is not None and loop_cl > 0:
                        row_pass = False
                    if anc_bsa is not None and anc_bsa < 1100.0:
                        row_pass = False
                    if b_pld is not None and b_pld < 80.0:
                        row_pass = False
                    if apo_plddt is not None and apo_plddt < 75.0:
                        row_pass = False
                    if apo_r is not None and apo_r > 2.0:
                        row_pass = False
                    if apo_mon_ok is not None and apo_mon_ok == 0:
                        row_pass = False
                    if hd_ip is not None and hd_ip >= 0.25:
                        row_pass = False
                    if reg6 is not None and reg6 < 0.80:
                        row_pass = False
                    if reg5 is not None and reg5 < 0.90:
                        row_pass = False
                    if n_ss is not None and n_ss < 2:
                        row_pass = False
                    if glob_ok is not None and glob_ok == 0:
                        row_pass = False
                    if rg_norm is not None and rg_norm > 2.70:
                        row_pass = False
                    if max_hlx is not None and max_hlx > 0.55:
                        row_pass = False
                else:
                    _, s4_ip = _parse_optional_float(row, "lccl_s4_bare_ipTM", "sushi4_ipTM")
                    _, v3_g_mean = _parse_optional_float(row, "lccl_s4_a3g3f_3seed_mean_ipTM")
                    _, v3_g_min = _parse_optional_float(row, "lccl_s4_a3g3f_3seed_min_ipTM")
                    _, a2_tgt_ip = _parse_optional_float(
                        row, "arm2_binder_vs_target_iptm", "lccl_s4_a3g3f_ipTM"
                    )
                    _, v3_ipsae = _parse_optional_float(row, "lccl_s4_a3g3f_ipSAE", "ipSAE")
                    _, s4_c45 = _parse_optional_int(row, "m2_sushi4_c45")
                    _, lccl_c45 = _parse_optional_int(row, "m2_lccl_c45")
                    _, anc_c45 = _parse_optional_int(row, "m2_anchor_c45")
                    _, ctld_c45 = _parse_optional_int(row, "fusion_ctld_c45_3seed_max", "fusion_ctld_c45")
                    _, anc_bsa = _parse_optional_float(row, "anchor_bsa_total")
                    _, s4_bsa = _parse_optional_float(row, "sushi4_bsa")
                    if s4_ip is not None and s4_ip < 0.70:
                        row_pass = False
                    if v3_g_mean is not None and v3_g_mean < 0.70:
                        row_pass = False
                    if v3_g_min is not None and v3_g_min < 0.65:
                        row_pass = False
                    if a2_tgt_ip is not None and a2_tgt_ip < 0.65:
                        row_pass = False
                    if v3_ipsae is not None and v3_ipsae < 0.35:
                        row_pass = False
                    if lccl_c45 is not None or anc_c45 is not None:
                        if s4_c45 is not None and s4_c45 < 10:
                            row_pass = False
                        if lccl_c45 is not None and lccl_c45 < 8:
                            row_pass = False
                        tot_anc = anc_c45 if anc_c45 is not None else ((s4_c45 or 0) + (lccl_c45 or 0))
                        if tot_anc < 20:
                            row_pass = False
                    else:
                        if s4_c45 is not None and s4_c45 < 15:
                            row_pass = False
                    if ctld_c45 is not None and ctld_c45 > 0:
                        row_pass = False
                    if fb_cl is not None and fb_cl > 0:
                        row_pass = False
                    if anc_bsa is not None:
                        if anc_bsa < 1250.0:
                            row_pass = False
                        if s4_bsa is not None and s4_bsa < 450.0:
                            row_pass = False
                    if "lccl_s4_bare_ipTM" in fset:
                        _, b_pld = _parse_optional_float(row, "binder_pLDDT")
                        _, apo_r = _parse_optional_float(row, "apo_ca_rmsd")
                        _, hd_ip = _parse_optional_float(row, "homodimer_ipTM")
                        _, reg6 = _parse_optional_float(row, "reglyco_n624_accept")
                        _, reg5 = _parse_optional_float(row, "reglyco_n523_accept")
                        _, d_term = _parse_optional_float(row, "d_term_glycent")
                        if b_pld is not None and b_pld < 80.0:
                            row_pass = False
                        if apo_plddt is not None and apo_plddt < 75.0:
                            row_pass = False
                        if apo_r is not None and apo_r > 2.0:
                            row_pass = False
                        if apo_mon_ok is not None and apo_mon_ok == 0:
                            row_pass = False
                        if hd_ip is not None and hd_ip >= 0.25:
                            row_pass = False
                        if reg6 is not None and reg6 < 0.80:
                            row_pass = False
                        if reg5 is not None and reg5 < 0.90:
                            row_pass = False
                        if d_term is not None and d_term > 28.0:
                            row_pass = False
                    if glob_ok is not None and glob_ok == 0:
                        row_pass = False
                    if rg_norm is not None and rg_norm > 2.70:
                        row_pass = False
                    if max_hlx is not None and max_hlx > 0.55:
                        row_pass = False
            elif profile == "linked_fusion":
                _, d_ip = _parse_optional_float(row, "dual_iptm", "dual_iptm_mean", "glyco_ipTM")
                _, d_prot = _parse_optional_float(row, "dual_prot_ipTM")
                _, d_gly = _parse_optional_float(row, "dual_m1_glyco_ipTM")
                _, d_eng = _parse_optional_int(row, "dual_engagement_ok")
                _, s4_c45 = _parse_optional_float(row, "m2_sushi4_c45", "m2_sushi4_c45_mean")
                _, s5c_c45 = _parse_optional_float(row, "m2_sushi5c_c45", "m2_sushi5c_c45_mean")
                _, s4s5_c45 = _parse_optional_float(row, "m2_s4s5_c45")
                _, m1_c45 = _parse_optional_float(row, "m1_n624_gly_c45", "m1_n624_gly_c45_mean")
                _, n523_c45 = _parse_optional_int(row, "fusion_n523_gly_c45")
                _, f_ctld = _parse_optional_int(row, "m2_ctld_c45", "fusion_ctld_c45")
                _, f994_cl = _parse_optional_int(row, "full994_clash_3A")
                _, bare_m1 = _parse_optional_int(row, "bare_m1_prot_c45")
                _, st_frac = _parse_optional_float(row, "stretch_frac")
                _, apo_m1 = _parse_optional_float(row, "apo_m1_pLDDT")
                _, apo_m2 = _parse_optional_float(row, "apo_m2_pLDDT")
                _, hd_ip = _parse_optional_float(row, "homodimer_ipTM")
                _, his6_ok = _parse_optional_int(row, "his6_dual_ok")
                _, apo_nc = _parse_optional_int(row, "apo_noncollapse_ok")
                _, apo_cnt = _parse_optional_int(row, "apo_intra_domain_contacts")
                is_batch1_schema = (
                    "m2_sushi5c_c45" in fset
                    or "dual_prot_ipTM" in fset
                    or "dual_m1_glyco_ipTM" in fset
                )
                if is_batch1_schema:
                    if d_ip is not None and d_ip < 0.40:
                        row_pass = False
                    if d_prot is not None and d_prot < 0.65:
                        row_pass = False
                    if d_gly is not None and d_gly < 0.60:
                        row_pass = False
                    if d_eng is not None and d_eng != 1:
                        row_pass = False
                    if s4_c45 is not None and s4_c45 < 10:
                        row_pass = False
                    if s5c_c45 is not None and s5c_c45 < 6:
                        row_pass = False
                    if s4s5_c45 is not None and s4s5_c45 < 16:
                        row_pass = False
                    if m1_c45 is None or m1_c45 < 15:
                        row_pass = False
                    if n523_c45 is not None and n523_c45 > 0:
                        row_pass = False
                    if f_ctld is not None and f_ctld > 0:
                        row_pass = False
                    if f994_cl is not None and f994_cl > 0:
                        row_pass = False
                    if bare_m1 is not None and bare_m1 > 10:
                        row_pass = False
                    if st_frac is not None and st_frac > 0.85:
                        row_pass = False
                    if apo_m1 is not None and apo_m1 < 80.0:
                        row_pass = False
                    if apo_m2 is not None and apo_m2 < 75.0:
                        row_pass = False
                    if hd_ip is not None and hd_ip >= 0.25:
                        row_pass = False
                    if his6_ok is not None and his6_ok != 1:
                        row_pass = False
                else:
                    if d_ip is None or d_ip < 0.40:
                        row_pass = False
                    if s4_c45 is None or s4_c45 < 15:
                        row_pass = False
                    if m1_c45 is None or m1_c45 < 10:
                        row_pass = False
                if apo_nc is not None and apo_nc != 1:
                    row_pass = False
                if apo_cnt is not None and apo_cnt > 10:
                    row_pass = False
                if fb_cl is not None and fb_cl > 0:
                    row_pass = False
            elif profile == "wave16":
                if "stage0_pass" in fset:
                    _, s0_ok = _parse_optional_bool(row, "stage0_pass")
                    row_pass = bool(s0_ok)
                elif "panel_pass" in fset:
                    _, p_ok = _parse_optional_bool(row, "panel_pass")
                    row_pass = bool(p_ok)
                else:
                    row_pass = False
            elif profile == "whole_enzyme_check":
                if is_map_table:
                    _, sug_rmsd = _parse_optional_float(row, "sugar_graft_rmsd")
                    if sug_rmsd is not None and sug_rmsd > 6.0:
                        row_pass = False
                    if fb_cl is not None and fb_cl > 0:
                        row_pass = False
                    if a2_cl is not None and a2_cl > 0:
                        row_pass = False
                else:
                    _, b_ok = _parse_optional_int(row, "binds_glyco_ok")
                    _, g_ip = _parse_optional_float(row, "glyco_ipTM")
                    _, m1_c45 = _parse_optional_int(row, "m1_n624_gly_c45")
                    if b_ok is not None:
                        if b_ok != 1:
                            row_pass = False
                    else:
                        if g_ip is None or g_ip < 0.40 or m1_c45 is None or m1_c45 < 15:
                            row_pass = False
                    if fb_cl is not None and fb_cl > 0:
                        row_pass = False
            if row_pass:
                passing_candidates += 1

    n_cand = len(cand_rows_nonref)

    # ROD_COLLAPSE if >50% of non-control candidates fail fold/rod sanity (monomer profiles only)
    if profile != "linked_fusion" and n_cand > 0 and (fold_fail_count / n_cand) > 0.50:
        issues.append(
            AuditIssue(
                file=label,
                line=1,
                rule="ROD_COLLAPSE",
                message=(
                    f"{fold_fail_count}/{n_cand} ({100.0 * fold_fail_count / n_cand:.1f}%) "
                    "non-control candidates failed fold/rod globularity sanity (>50%)"
                ),
            )
        )
        verdict = _elevate_verdict(verdict, "ROUND_FAILED")

    # (d) BACKBONE_PSEUDOREPLICATION
    unique_bbs: set[str] = set()
    if "parent_backbone_id" in fset and n_cand >= 3:
        bb_counts = Counter(
            (r.get("parent_backbone_id") or "").strip()
            for _, _, r in cand_rows_nonref
            if (r.get("parent_backbone_id") or "").strip()
        )
        unique_bbs = set(bb_counts.keys())
        if bb_counts:
            top_bb, top_cnt = bb_counts.most_common(1)[0]
            if len(unique_bbs) == 1 or (top_cnt >= 3 and (top_cnt / n_cand) >= 0.75):
                issues.append(
                    AuditIssue(
                        file=label,
                        line=1,
                        rule="BACKBONE_PSEUDOREPLICATION",
                        message=(
                            f"backbone pseudoreplication: {top_cnt}/{n_cand} candidates share single "
                            f"parent_backbone_id={top_bb!r} (unique={len(unique_bbs)})"
                        ),
                    )
                )
                verdict = _elevate_verdict(verdict, "ROUND_FAILED")

    # (e) ROUND_FAILED_ZERO_PASS
    if int(min_pass_count) > 0 and passing_candidates < int(min_pass_count):
        msg_detail = (
            "0 non-control candidate rows present"
            if n_cand == 0
            else f"{passing_candidates}/{n_cand} non-control candidates passed"
        )
        issues.append(
            AuditIssue(
                file=label,
                line=1,
                rule="ROUND_FAILED_ZERO_PASS",
                message=f"profile={profile}: {msg_detail} (required min_pass_count={min_pass_count})",
            )
        )
        verdict = _elevate_verdict(verdict, "ROUND_FAILED")

    stats = {
        "file": label,
        "profile": profile,
        "total_rows": len(rows),
        "positive_controls": pos_ctrl_rows,
        "negative_controls": neg_ctrl_rows,
        "candidate_rows": n_cand,
        "passing_candidates": passing_candidates,
        "fold_fail_count": fold_fail_count,
        "unique_backbones": len(unique_bbs),
        "verdict": verdict,
    }
    return verdict, issues, stats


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
    parser.add_argument(
        "--allow-wt-lectin-pro",
        action="store_true",
        help=(
            "Waive ONLY the exact 9 native Prolines strictly inside the WT Gal3C-C173S "
            "(WT / R186S / 7A_ctl) span on explicitly WT_LECTIN-* prefixed rows while still "
            "enforcing 0 Cys, 0 sequon, and 0 Pro on M2 + linker."
        ),
    )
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
        choices=["auto", "m1_pocket", "m2_anchor", "linked_fusion", "whole_enzyme_check", "wave16"],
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
            allow_wt_lectin_pro=bool(getattr(args, "allow_wt_lectin_pro", False)),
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

    for round_tsv in getattr(args, "check_round", []) or []:
        checked_files += 1
        r_verdict, r_issues, _ = check_round_tsv(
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
