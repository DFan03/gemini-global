# `<Tool Name>` Dossier (`<Short Campaign Role>`)

**STATUS: SUGGESTION, written by `Si · Silicon` (`inherit` model, never DeepSeek) from public sources only, NOT yet human-checked. Nothing was installed or run. Decision line: <1-sentence bold recommendation stating whether/how to run `<tool>` locally/offline on `work`, key mode/flags to lock, and top blockers for human check>.**

- **Repository:** `<https://github.com/org/repo>` @ pinned commit `<40-char SHA>` (`<release tag / date>`)
- **Primary Publication(s):** `<Authors YYYY, Journal/Preprint, PMID, DOI, lit-kb citekey>`
- **Server Compatibility (`work`):** Ubuntu 20.04 (`glibc 2.31`), `1x A100-80GB` (`CUDA <= 12.8`), offline/HF-mirror (`HF_ENDPOINT=https://hf-mirror.com`), user-space `/data/dongli/` only (`no sudo`, `no docker`).

---

## 0. What It Is (3–5 Lines)
- **Core Mechanism:** `<1-sentence refresher on model/algorithm architecture>`
- **Inputs -> Outputs:** `<Exact file formats, chain/residue conventions, and score outputs>`
- **Offline / Telemetry Check:** `<Confirm local-only execution; flag any remote fetch flags (--uniprot, --pdb-id, hosted NIM/API) as FORBIDDEN>`

---

## 1. Licence & Weights Check (`CLAUDE.md` Company Compliance)
| Component | Exact Licence | Commercial Use Allowed? | Source (`file:line` / URL) | Notes / Legal Blocker |
|---|---|---|---|---|
| Source code | `<e.g., MIT / Apache-2.0 / AGPL-3.0>` | `<Yes / Check / No>` | `LICENSE:1` | `<Notes>` |
| Model weights | `<e.g., CC-BY-4.0 / CC-BY-NC-4.0 / Custom>` | `<Yes / NO (Non-Commercial)>` | `MODEL_CARD.md:<line>` | `<Stop & flag if NC>` |
| Bundled DB / assets | `<Licence>` | `<Yes / Check / No>` | `<file:line>` | `<Notes>` |

---

## 2. Code-Level Audit: Complete CLI / Config / YAML Option Table
*(Read directly from parser/config source files at pinned SHA `<SHA>`; never copied blindly from README. Approximate lines marked `~` must be re-grepped before quoting.)*

- **Entry Point(s):** `<path/to/cli.py or crate>`
- **Install / Binary Route on `work` (Read-Only Plan, NOT Executed):** `<conda/pip/binary dependencies, glibc/CUDA check, weight size & mirror route>`

| Option / YAML Key | Type | Code Default | What It Does | Source (`file:line`) | Suggested Setting `[SUGGESTION]` | Confidence |
|---|---|---|---|---|---|---|
| `<--flag_a>` | `<str/int/float/bool>` | `<default>` | `<Exact behavior from code>` | `<src/cli.py:123>` | `<Suggested value for our task>` | `<high/med/low>` |
| `<--flag_b>` | `<type>` | `<default>` | `<Exact behavior>` | `<configs/base.yaml:45>` | `<DO NOT USE if sends data / alters target>` | `<high>` |

---

## 3. Paper-Level Workflow, Benchmarks & Caveats (Full Text + SI)
*(Extracted from full text, Methods, and Supplementary Information — never abstract-only. Include exact section/page anchors and grep-verified quotes for key thresholds.)*

- **Published End-to-End Workflow:**
  1. `<Step 1 + exact settings cited (Section / Page / SI Table)>`
  2. `<Step 2 + filtering cutoffs with verbatim quote: "...">`
  3. `<Validation protocol & sample sizes>`
- **Reported Success Rates & Regime Tested:** `<Exact wet-lab or benchmark hit rates, target classes tested, and where it failed>`
- **Stated & Evident Biophysical Limitations:** `<Rigid backbone assumptions, missing glycan/solvent terms, sequence biases, ensemble limits>`

---

## 4. Repo-vs-Paper Discrepancies
| Topic / Parameter | Paper / SI States (Section/Page) | Repo Code Does (`file:line`) | Practical Impact on Our Pipeline |
|---|---|---|---|
| `<e.g., Sampling steps / loss sign / flag name>` | `<Paper quote or value>` | `<Code behavior at SHA>` | `<How we should handle or verify>` |

---

## 5. Suggested Integration & Smoke-Test Plan `[SUGGESTION]`
1. **Recommended Pipeline Role:** `<Which Chaperone stage block uses it; hard gate vs ranking score>`
2. **Project Rule Compliance:**
   - `0 Cys / 0 Pro` enforcement mechanism (`--bias_AA "C:-100,P:-100"` / `--inverse_fold_avoid CP` / downstream check): `<detail>`
   - Offline isolation (`--offline`, local cache under `/data/dongli/`): `<detail>`
3. **2-Minute Smoke Test (for `Neon` AFTER Human Approval):** `<Public PDB e.g. reference/1UBQ.pdb, expected runtime, output file + count assertions>`

---

## 6. Open Questions for the Human Check
1. `<Licence / weights commercial-use confirmation if non-MIT/Apache?>`
2. `<Specific parameter choice where paper and code diverge?>`
3. `<Server glibc / mirror / VRAM question to verify in smoke test?>`

---

## 7. Provenance: `READ` vs `NOT read`
- **READ:** `<List every repo file path (@ commit SHA), paper main text, Methods, and SI files inspected in full>`
- **NOT read:** `<Explicitly list any unread submodules, CUDA kernels, extended data tables, or competing tools not compared>`
