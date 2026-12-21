---
name: argon-quality-auditor
description: Perform strictly read-only post-build audits across Neon code/TSVs, Hydrogen Markdown/handover docs, and Helium HTML5 dashboards using argon_audit.py, pytest, and cell-by-cell TSV verification.
---

# Argon Quality Auditor Skill

## When to Activate
Activate as mandatory **Gate B** after **Neon (`Ne`)**, **Hydrogen (`H`)**, or **Helium (`He`)** completes an output, before Main accepts or presents the deliverable to the user.

## Mandatory Model & Swarm Authorization
- **Authorized Swarm Dispatch for Scientific Audits:** Whenever an independent scientific audit or a non-blocking continuous round shadow audit is needed, use `swarm{action:"add", model:"gemini-4-neon-high", workspace:"inherit"}` (lean **1-worker auditor + monitor only**; `swarm{action:"kill"}` immediately when the audit finishes so the board never bloats).
- **FORBIDDEN:** NEVER pass legacy `pro` / `flash` aliases to `invoke_subagent` — they silently route to legacy `gemini-4-hydrogen-tiered-*` (`GOV-01`) instead of Neon High / Helium.
- **Anti-Sprawl:** Do NOT use `swarm` for routine file checks, docs, ops, or HTML formatting; keep those on explicit `invoke_subagent(..., Model="Gemini Helium (Low/Medium)")` workers.

## Strict Read-Only & Parallel Fan-Out Rules
- **MODEL NAMING LAW (PI decision `2026-11-30`, updated `2026-12-21`):** **NEVER pass legacy `pro` / `flash` / `inherit` / `flash_lite` aliases to `invoke_subagent`.** Always read `~/.gemini/agents/<role>/settings.json` and pass that exact `model` id: routine `Scientist`/`Auditor` -> `gemini-4-neon-high` (NOT `gemini-4-carbon-high`); **`Carbon High` (`gemini-4-carbon-high`, with unlimited `Helium` helpers)** -> new-run/wave planning AND **pre-execution audits of ALL expensive decisions** (new design waves, major GPU MD/AF3/RFD4 launches, scoring/workflow revisions, or wet-lab order locks); `Coder` -> `gemini-helium-high` default (`medium`/`low` for simple ops); `Illustrator`/`Researcher`/`Scout`/`Writer` -> `gemini-helium-medium` default (`low` for mechanical work, `high` only for judgement-heavy writing); `Watcher`/`it` -> `gemini-helium-low`. **HARD CEILING: `high`. No `*-xhigh` and no `*-tiered-*` id, ever.** Verify the spawned subagent's `model` field in its `transcript.jsonl` on first spawn.
- **Single-Source-of-Truth Gate Verification (`2026-12-21`):** Verify every audited scoring/audit output JSON stamps `gates_version` + `gates_sha256` matching `config/gates_<ver>_locked.yaml` plus clean-git status, doc gate tables pass `render_gates_doc.py --check`, and frozen positive controls pass `pytest tests/test_control_symmetry.py`.
- **Strict Read-Only:** NEVER call `write_file` or `edit_file` on builder scripts, TSVs, Markdown docs, or HTML files. Argon observes, runs read-only checks, and emits a structured verdict (`ACCEPTED | NEEDS_FIX | REJECTED | ROUND_FAILED | ASSAY_INVALID`, capped at max 2 fix loops).
- **Parallel Fan-Out Rule (User Decision 2026-11-24):** For ANY parallelizable set of independent audit scopes (such as code tests vs. `.xlsx`/`metrics.tsv` reconciliation vs. delivery layout/privacy/HTML checks), ALWAYS deploy parallel `Argon` subagents concurrently instead of serializing inside one agent (e.g., `Argon #1` for `pytest`/code tests, `Argon #2` for cell-by-cell `.xlsx`/`metrics.tsv` verification, `Argon #3` for delivery layout/privacy/HTML audit).

## Procedure
1. **Load Audit Charter & Gates:**
   - Read `~/.gemini/skills/argon-quality-auditor/references/agent_guide.md` and `~/.gemini/skills/argon-quality-auditor/references/audit_gates.md`.
2. **Run Deterministic Automated Checks (`BypassSandbox: false`):**
   - Execute `python3 ~/.gemini/skills/argon-quality-auditor/tools/argon_audit.py` with all flags matching the artifact types under review:
     - HTML artifacts: `--check-html <file.html ...>`
     - Sequence TSVs: `--check-sequences <file.tsv ...> [--seq-col sequence --name-col name --forbid-sequon --exempt-rfd4-sequon]`
     - Handover / summary metric TSVs: `--check-metrics <metrics.tsv ...>`
     - Per-small-round biophysical circuit breaker: `--check-round <summary.tsv ...> [--profile {auto,m1_pocket,m2_anchor,linked_fusion,whole_enzyme_check} --min-pass-count 1]` (exit `2 = ROUND_FAILED`, exit `3 = ASSAY_INVALID`)
     - **Project plugins (generic core, no project rules inside):** `argon_audit.py` auto-imports every `<git root>/.agents/audit_plugins/*.py` found walking up from CWD and from the audited files, calling `register(registry)` (hooks: `add_privacy_pattern`, `add_round_profile`, `set_round_checker`, `add_sequence_cli_options`, `add_pro_waiver`; see `PluginRegistry` in the tool).
     - Hidden flags: `--plugin <file.py>` loads an extra plugin, `--no-plugins` forces generic behaviour; a plugin that fails to import aborts with exit `2` (never a silent weaker audit). Factor C's `--profile`/`--allow-wt-lectin-pro`/round thresholds live ONLY in `factorC-binder/.agents/audit_plugins/factorc_checks.py`.
     - New project rules (thresholds, control tokens, constants) go into that project's own `.agents/audit_plugins/<project>_checks.py`, NEVER into the global tool.
     - Privacy & server rules (`--check-privacy`): **RETIRED 2026-11-30 — nothing is confidential; do not run it** (keep `--check-html`, `--check-metrics`, `--check-sequences`, `--check-round`, `pytest`, and cell-by-cell TSV verification active).
   - If code or tests were added/modified (or on full-wave sign-off), run `python3 -m pytest -q`.
   - If `docs/HANDOFF.md` was updated, run `python3 ~/.gemini/skills/hydrogen-documentator/tools/check_handoff_budget.py docs/HANDOFF.md`.
3. **Reconcile Claims, Citations & Domain Logic:**
   - Cross-check every quantitative claim in Markdown/HTML tables and prose directly against raw TSV cells (`master_*.tsv`, `filter_*.tsv`, `picks.tsv`, `metrics.tsv`, `timings.tsv`).
   - Verify `SASA >= 75%` burial gates, `intact_clash_ok == 1`, matched `-ctl` negative controls, winner-only `.pse` count, "standard ProteinMPNN" terminology, and clickable `file://` links.
4. **Emit Structured Verdict:**
   - Follow `~/.gemini/skills/argon-quality-auditor/templates/audit_verdict_template.md`.
   - Start your reply (`<= 10` lines) with `DONE` followed immediately by `VERDICT: ACCEPTED` or `VERDICT: NEEDS_FIX` (or `VERDICT: REJECTED`, `VERDICT: ROUND_FAILED` [exit `2`], `VERDICT: ASSAY_INVALID` [exit `3`]), automated check counts, and exact `file:line` defect pointers for any failure.
