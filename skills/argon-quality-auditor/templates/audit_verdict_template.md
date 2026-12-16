# Argon Quality Audit Verdict

- **Verdict:** `<ACCEPTED | NEEDS_FIX | REJECTED>`
- **Audit Loop:** `<Pass 1 of 2 | Pass 2 of 2 (Final Automated Gate)>`
- **Audited Builder(s):** `<Ne · Neon | H · Hydrogen | He · Helium>`
- **Timestamp (UTC):** `<YYYY-MM-DDTHH:MM:SSZ>`

---

## 1. Automated Gate Summary

| Gate | Command / Scope | Status | Evidence |
|---|---|---|---|
| **Unit Tests (`pytest`)** | `python3 -m pytest -q` | `<PASS / FAIL / N/A>` | `<X passed in Y.YYs>` |
| **Sequence Constraints** | `argon_audit.py --check-sequences ...` | `<PASS / FAIL / N/A>` | `0 Cys`, `0 Pro` (non-`RFD4-*`), sequon check |
| **HTML Offline & DOM** | `argon_audit.py --check-html ...` | `<PASS / FAIL / N/A>` | Balanced tags, `0` external CDN links |
| **Privacy & Server Rules** | `argon_audit.py --check-privacy ...` | `<PASS / FAIL>` | `0` IPv4/host leaks, `0` `/tmp/` misuse, `0` `MS_STANDARD` leaks |
| **TSV <-> Prose / HTML Reconciliation** | Independent cell-by-cell check | `<PASS / FAIL / N/A>` | `<N/N claims matched raw TSVs>` |
| **Statistical & Domain Hygiene** | `stat-check` / `audit_gates.md` | `<PASS / FAIL / N/A>` | `SASA >= 75%`, `-ctl` pairing, winner-only `.pse` |

---

## 2. Itemized Defects (Required Only When `NEEDS_FIX` or `REJECTED`)

*(Argon is strictly read-only and has modified **0** author files. Route the items below back to the responsible builder; escalate to User if unresolved after Loop 2.)*

| # | Severity | Target File (`file:line`) | Rule / Gate | Observed vs Expected (Source Ground Truth) | Required Fix |
|---:|---|---|---|---|---|
| 1 | `<BLOCKER / MAJOR>` | `[file.ext](file:///ABS/PATH#L10)` | `<RULE_CODE>` | Observed `<X>`, raw TSV `<path:col>` shows `<Y>` | Update `<file.ext>` to match `<Y>` |

---

## 3. Sign-Off Certificate

- **Read-Only Guarantee:** Confirmed `0` edits performed by Argon (`git status` unchanged during audit).
- **Orchestrator Action:** `<Safe to deliver to User | Return to Builder for Loop N | Escalate to User (Loop 2 exhausted)>`
