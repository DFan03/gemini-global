# IP Firewall, Retrieval, Batch Triage, Quote Verification & FTO Rules

Project-agnostic operational specification for `literature-research`.

## 1. Generic IP Firewall Checklist
Before issuing ANY external web search or LLM API call:
1. **Load Active Project Redlines:** Inspect `<project_root>/AGENTS.md` and
   `<project_root>/.agents/` (skills, rules, memory) to extract proprietary
   names, sequence strings, UniProt/PDB IDs marked confidential, internal
   project/wave codenames, unpublished hit IDs, and server hostnames/IPs.
2. **Sanitize Queries & Prompts:**
   - Replace proprietary targets or internal constructs with standard public
     family names, EC numbers, or generic biophysical mechanisms.
   - Public-In / Generic-Out: only public abstracts, full-text papers, or
     published patents may enter external LLM context; prompts must request
     generic factual/tabular extraction only.
3. **Pre-Flight Regex Lint:** Check every outbound query and batch JSONL prompt
   locally against the project redline pattern list and `SECRET`/`KEY`/`TOKEN`
   patterns before network transmission. Abort immediately if any match occurs.
4. **Credential Hygiene:** API keys stay exclusively in
   `~/.gemini/config/deepseek.env` (`chmod 600`). Never echo, log, or paste keys.

## 2. OA-First Full-Text Retrieval Hierarchy
Retrieve full text (main text + Methods + Supplementary Information) in order:
1. **PubMed / PMC / EuropePMC** (XML/HTML full text for open-access articles).
2. **arXiv / bioRxiv / medRxiv** (full-text HTML/PDF; tag `preprint_fulltext`).
3. **CrossRef / Unpaywall** (resolve authoritative DOI and open-access PDF URL).
4. **Google Patents / EPO / USPTO / WIPO** (full specification + claims for FTO).
5. **`scihub-cli`** (via `~/.gemini/skills/scihub-cli/SKILL.md`), writing PDFs
   and Markdown to git-ignored `<project_root>/reference/literature/raw_corpus/`
   while respecting publisher terms and access rights.

Provenance tags (mandatory in `manifest.json` and `extraction_schema.json`):
- `peer_reviewed_fulltext`
- `preprint_fulltext`
- `patent_fulltext`
- `abstract_only` (blocked from claiming verified methods/thresholds)

## 3. Parallel Batch Triage Workflow (`deepseek-flash`)
1. **Preflight:** Run a single-item dry check on public text with
   `python3 ~/.gemini/skills/deepseek-api/scripts/deepseek_call.py --model deepseek-flash --temperature 0 --json`.
2. **Concurrent Batching:** For corpus triage or multi-paper extraction, invoke
   `call_deepseek(..., model="deepseek-flash", temperature=0.0, json_mode=True)`
   from a Python `ThreadPoolExecutor(max_workers<=64)` reading inputs from a
   local JSONL and writing resumable outputs by `citekey`/`doi`.
3. **Model Guard:** Default strictly to `deepseek-flash`. Only use
   `deepseek-v4-pro` when explicitly authorized for deep cross-paper synthesis.

## 4. Verbatim Quote Verification Protocol
1. **No Memory Numbers:** Every extracted threshold, `Kd`, `kcat/Km`, yield,
   pH/temperature optimum, or mutation effect must come directly from the local
   full text (primary Results, Methods, Tables, or SI — never review abstracts).
2. **Exact Condition Tuple:** Capture `buffer`, `pH`, `temperature`, `substrate`,
   `concentration`, `timepoint`, and `assay_system`. Write `"NOT STATED"` for
   any omitted parameter; never extrapolate defaults.
3. **Evidence Grading:**
   - `direct_experimental_proof`: measured assay/kinetic/structural result on
     the stated variant or condition in primary data.
   - `structural_inference`: qualitative docking, homology model, or visual
     pocket inspection without mutational/kinetic confirmation.
   - `untested_speculation`: Discussion/Introduction hypothesis not tested in
     the paper.
4. **Automated Substring Verification:** Normalize whitespace (`" ".join(s.split())`)
   and verify `quote in normalized_source_text` via Python or `grep -F` on
   `raw_corpus/`. Set `verified_in_local_text: true` only when confirmed; drop
   or quarantine any unverified claim.

## 5. FTO & Patent-Claim Verification Checklist
1. Record patent number, kind code (e.g., `A1` application vs. `B2` granted),
   jurisdiction, priority/filing/publication dates, expiry projection, and
   assignee/legal status.
2. Separate **independent claims** (broadest legal boundary) from **dependent
   claims** (narrowed species/ranges).
3. Extract verbatim sequence identity thresholds, Markush group definitions,
   required functional limitations, and whether claimed scope is backed by
   **enabled working examples** versus **prophetic examples**.
4. Log every claim check with `claim_number`, `claim_type`, and
   `verbatim_claim_excerpt` inside `patent_claims[]`.
