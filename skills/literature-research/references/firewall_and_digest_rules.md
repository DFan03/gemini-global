# Public-Only Egress Firewall & Quote-Verified Digest Rules (`C · Carbon`)

Binding operating rules for `~/.gemini/skills/literature-research/` (`CLAUDE.md`, `~/.gemini/skills/literature-research/references/paper_digest.md`, and `~/.gemini/skills/literature-research/references/lit_kb.md`).

---

## 1. Hard Public-Only Outbound Firewall (`tools/carbon_deepseek.py`)
Company targets, sequences, and production-batch mass-spec reports stay **strictly on the server / local repo** (`CLAUDE.md`). Before any prompt, `--system` string, `-c` context file, or `--batch-jsonl` record leaves the machine to `api.deepseek.com` (or any literature search API):

1. **Mandatory Wrapper Enforcement:**
   - Every DeepSeek call MUST go through `python3 ~/.gemini/skills/literature-research/tools/carbon_deepseek.py` (never invoke `~/.gemini/skills/deepseek-api/scripts/deepseek_call.py` directly on project files).
   - `scan_for_company_data(text, paths)` executes **before** any network socket or API key access and exits non-zero (`code 3`) if any prompt or `-c` file path/content matches:
     - Target identifiers: `P28175`, `Tachypleus`.
2. **Model Gate (`--allow-pro`):**
   - Default model is `deepseek-flash` (`DeepSeek-V4.1-Flash-1017`).
   - Requesting `--model deepseek-v4-pro` (`DeepSeek-V4-Pro-0813`) exits non-zero (`code 2`) unless `--allow-pro` is explicitly passed pursuant to confirmed user/orchestrator sign-off.
3. **Query De-Identification Pattern:**
4. **Zero Secret Leakage:**
   - Never echo, print, or log `DEEPSEEK_API_KEY` or `~/.gemini/config/deepseek.env`. Always run `--dry-run` in sandboxed mode (`BypassSandbox: false`) first before running the single network step.

---

## 2. Text-First Retrieval & Verbatim Quote Verification Rules
1. **Prefer Plain Text Over PDFs (`docs/agent_playbook.md`):**
   - Retrieve `PMC` full-text XML/HTML, `arXiv` HTML/LaTeX source, or `bioRxiv` full-text HTML first.
   - Use `scihub-cli <ids.txt> --output reference/literature/pdfs --to-md` or `~/.gemini/skills/literature-research/tools/fetch_oa.py` when authorized PDF-to-Markdown conversion is required. Raw PDFs/XML stay git-ignored under `reference/literature/pdfs/`.
   - Never cite an unread paper as full-text: if only the abstract is available, set `source_status: "abstract_only"` and `lit-kb` status `to-read (abstract only)`.
2. **Staged Search-Reading (`paper-digest`):**
   - Do not dump 50-page PDFs blindly into prompts. Screen titles/abstracts in parallel via `--batch-jsonl` (`--workers 32..64`), then extract targeted `Methods` / `Results` / `Supplementary Information` text slices with `--json` matching `templates/extraction_schema.json`.
   - DeepSeek **never chooses our project's methods** — it extracts what the authors did, with `"NOT STATED"` whenever a parameter is absent.
3. **100% Local Substring / Grep Verification (`inherit` Reader):**
   - After `carbon_deepseek.py` returns candidate JSON, verify every entry in `verbatim_quotes` and `parameters` against the local `.txt`/`.md` source file.
   - Normalize only trivial whitespace when checking; if a quoted sentence or threshold number does NOT exist in the source text, **delete it** rather than paraphrasing.
   - Mark `reference/literature/papers/<citekey>.md` as `status: verified` ONLY after all quotes and numbers pass local verification, and surface new `SUMMARY.md` files for user review (`CLAUDE.md`).
