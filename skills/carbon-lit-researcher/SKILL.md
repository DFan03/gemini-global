---
name: carbon-lit-researcher
description: >-
  Search, batch-screen, and extract quote-verified methodological rules and
  numerical thresholds from public scientific papers using the firewalled
  carbon_deepseek.py wrapper (deepseek-flash default, up to 64 workers),
  scihub-cli/PMC/arXiv full text, and the reference/literature/ knowledge base.
---

# Carbon Scientific Literature Researcher Skill (`C`)

## Procedure
1. **Load Charter, Firewall Rules & Existing KB:**
   - Read [AGENT.md](../../../agents/carbon-literature/AGENT.md) and [firewall_and_digest_rules.md](../../../agents/carbon-literature/references/firewall_and_digest_rules.md).
   - Search `reference/literature/INDEX.md` (`.claude/skills/lit-kb/SKILL.md`) first so existing verified papers are reused; log every new external search in `reference/literature/search_log.md`.
2. **Retrieve Public Full Text (Text-First):**
   - Formulate **strictly generic public queries** (zero `P28175`, `Tachypleus`, `CTTNGT`, or `MS_STANDARD` terms).
   - Fetch open full text via PMC XML/HTML, arXiv, bioRxiv, `.claude/skills/lit-kb/fetch_oa.py`, or `scihub-cli <list.txt> --output reference/literature/pdfs --to-md` (raw PDFs stay git-ignored in `reference/literature/pdfs/`). Flag preprints as `full_text_preprint` and abstract-only hits as `abstract_only`.
3. **Run Firewalled DeepSeek Triage / Extraction (`carbon_deepseek.py`):**
   - Always invoke [carbon_deepseek.py](../../../agents/carbon-literature/tools/carbon_deepseek.py) (defaults to `--model deepseek-flash`; `--model deepseek-v4-pro` is blocked unless `--allow-pro` is explicitly authorized).
   - **Step 3a (Sandboxed Dry-Run Check — `BypassSandbox: false`):**
     ```bash
     python3 agents/carbon-literature/tools/carbon_deepseek.py \
       --dry-run --json -c path/to/public_paper.txt \
       --prompt "Extract JSON matching extraction_schema.json; use NOT STATED when absent."
     ```
   - **Step 3b (Live Call or Concurrent Batch — `BypassSandbox: true` only if sandbox blocks HTTPS):**
     - Single paper digest: remove `--dry-run` and conform output to [extraction_schema.json](../../../agents/carbon-literature/templates/extraction_schema.json).
     - Bulk abstract triage (resumable, up to 64 threads):
       ```bash
       python3 agents/carbon-literature/tools/carbon_deepseek.py \
         --batch-jsonl scratch/abstracts.jsonl \
         --out-jsonl scratch/triage_out.jsonl \
         --workers 32 --json
       ```
4. **Verify Quotes Locally (`inherit`) & Update `lit-kb`:**
   - Check every extracted `verbatim_quotes` string and numerical parameter against the local source text (`grep -F` / Python substring check). Drop any unverified number or quote.
   - Record verified notes in `reference/literature/papers/<citekey>.md` (`status: verified`) and write `SUMMARY.md` where requested for human sign-off.
5. **Return Concise Summary:**
   - Start reply with `DONE` / `DONE_WITH_CONCERNS` (`<= 10` lines) listing citekeys added/verified, firewall pass status, and output paths.
