---
name: literature-research
description: >-
  Searches, retrieves full text for, batch-screens, and performs quote-verified
  extraction and patent/FTO audits across public scientific literature in any
  domain using OA-first retrieval (scihub-cli, PMC, EuropePMC, arXiv) and
  firewalled parallel batch triage (deepseek-flash).
---

# Scientific Literature Research & Extraction Skill

Universal playbook for public literature discovery, full-text acquisition,
parallel batch screening, quote-verified data extraction, and patent/FTO
auditing across biology, chemistry, protein engineering, ML, and wet-lab
assays.

## 1. Dynamic Project-Agnostic IP Firewall
Before sending ANY query, abstract, or prompt to a web search tool or external
LLM API:
1. Read `<project_root>/AGENTS.md` and `<project_root>/.agents/` (if present) to
   collect the active project's confidential, proprietary, or redline terms
   (target names, accessions, unpublished sequences, internal codenames, assay
   hit IDs, server IPs/paths).
2. Enforce the **Public-In / Generic-Out Boundary**:
   - Send ONLY public identifiers, generic mechanistic terms, or public
     paper/patent text to external APIs.
   - NEVER include unpublished sequences, proprietary designs, internal wave or
     project codenames, or infrastructure details in external prompts.
3. Run a local pre-flight string/regex check against the project redline list
   before dispatching any search or batch API job; abort on any match.
4. See [references/firewall_and_quote_rules.md](references/firewall_and_quote_rules.md)
   for the full firewall checklist.

## 2. Standard Project Knowledge-Base Layout
Store and reuse verified literature inside the active project at:
- `<project_root>/reference/literature/manifest.json` — canonical index of
  fetched papers/patents (`citekey`, `doi`, `pmid`, `source_type`, `status`).
- `<project_root>/reference/literature/raw_corpus/` — git-ignored raw PDFs,
  XMLs, and converted Markdown full text.
- `<project_root>/reference/literature/extracted/` — quote-verified per-paper
  JSON records conforming to `resources/extraction_schema.json`.
- `<project_root>/reference/literature/synthesis/` — cross-paper evidence
  tables, FTO matrices, and domain summaries.

Always inspect `manifest.json` (and any existing `extracted/` JSONs) before
issuing external searches or downloading duplicates.

## 3. Retrieval & Parallel Batch Screening Workflow
Compose cleanly with the existing global tool skills:
1. **OA-First Full-Text Retrieval (`scihub-cli` skill):**
   - Read `~/.gemini/skills/scihub-cli/SKILL.md`.
   - Follow the retrieval hierarchy: `PubMed / PMC / EuropePMC` ->
     `arXiv / bioRxiv / medRxiv` -> `CrossRef / Unpaywall` -> `scihub-cli`
     (respecting publisher terms and access rights).
   - Convert PDFs to Markdown locally under `raw_corpus/` via:
     ```bash
     scihub-cli <identifiers.txt> \
       --output <project_root>/reference/literature/raw_corpus \
       --to-md --md-output <project_root>/reference/literature/raw_corpus/md
     ```
   - Tag every source honestly as `peer_reviewed_fulltext`, `preprint_fulltext`,
     `patent_fulltext`, or `abstract_only`. Never present `abstract_only` or
     preprint data as peer-reviewed experimental proof.
2. **Parallel Batch Triage & Extraction (`deepseek-api` skill):**
   - Read `~/.gemini/skills/deepseek-api/SKILL.md` and use
     `~/.gemini/skills/deepseek-api/scripts/deepseek_call.py` (reads API key
     from `~/.gemini/config/deepseek.env` — NEVER print, echo, or commit keys).
   - Default to `--model deepseek-flash --temperature 0 --json`; reserve
     `deepseek-v4-pro` strictly for explicitly authorized deep synthesis.
   - For high-volume abstract screening or multi-paper extraction, fan out
     `call_deepseek(..., model="deepseek-flash", json_mode=True)` across up to
     `64` worker threads in a resumable script after passing the IP firewall check.

## 4. Quote-Verified Extraction & Anti-Hallucination Law
1. **Strict Schema Conformance:** Write every paper digest to
   `<project_root>/reference/literature/extracted/<citekey>.json` matching
   [resources/extraction_schema.json](resources/extraction_schema.json).
2. **Mandatory Provenance Tuple:** Every extracted claim, numerical threshold,
   mutation effect, or protocol step MUST cite:
   - `DOI / PMID / patent_number`
   - `location` (exact Section, Table, Figure, or Claim number)
   - `quote` (exact verbatim substring from the local `raw_corpus/` text)
   - `conditions` (`buffer`, `pH`, `temperature`, `substrate`, `concentration`,
     `timepoint`, `assay_system` — use `"NOT STATED"` when absent; never guess).
3. **Evidence Separation:** Grade every entry explicitly as:
   - `direct_experimental_proof` — measured biochemical/biophysical/wet-lab data
     in primary text, tables, or figures.
   - `structural_inference` — crystal/cryo-EM inspection or computational model.
   - `untested_speculation` — author hypothesis without measured data.
4. **Primary-Source Rule:** Verify numbers directly against primary Results,
   Methods, Tables, and Supplementary tables — never rely on secondary review
   abstracts or LLM memory.
5. **Local Substring Audit:** Run a local `grep -F` or Python check confirming
   every `quote` and numeric threshold appears verbatim in `raw_corpus/`. Drop
   or flag any claim failing local verification.
6. **Confidence Scoring & Trap Checklist:** Score every claim and run the trap
   checklist in [references/confidence_rubric.md](references/confidence_rubric.md).

## 5. Patent & Freedom-to-Operate (FTO) Audit Mode
When auditing patents:
- Retrieve full patent text and distinguish **independent vs. dependent claims**,
  **Markush/sequence identity thresholds**, **enabled working examples** vs.
  **prophetic examples**, and **jurisdiction / priority / expiry / legal status**.
- Never infer FTO clearance from an abstract or title alone; extract verbatim
  claim limitations into `patent_claims[]`.

## 6. Integration with `evidence-map-builder`
Emit structured residue/site/mutation records in `mutations_sar[]` (with
`site`, `wt_residue`, `mutant_residue`, `numbering_scheme`, `measured_effect`,
`fold_change_or_value`, `conditions`, `evidence_grade`, `quote`, `location`)
so `evidence-map-builder` can ingest verified records directly into
`site_confidence_ledger.json` without manual reformatting.

## 7. Output Contract
Return a concise summary (`<= 12` lines) listing: status (`DONE`,
`DONE_WITH_CONCERNS`, or `BLOCKED`), firewall check result, citekeys verified
and source types, local quote-verification pass rate, and exact output paths
under `<project_root>/reference/literature/`.
