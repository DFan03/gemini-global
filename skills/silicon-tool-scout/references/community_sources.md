# Vetted Community Sources & Supply-Chain Pinning Rules (`Si · Silicon`)

Reference guide for `~/.gemini/skills/silicon-tool-scout/` covering high-signal protein-design ecosystems, retrieval order, and Antigravity (`agy-customizations`) security rules.

---

## 1. Text-First Retrieval Hierarchy (`docs/agent_playbook.md`)
Always prefer structured plain text over binary PDFs or opaque web SPAs:
1. **GitHub Raw / Source Trees:** Inspect exact `argparse`/`hydra`/`clap` definitions, `pyproject.toml`/`Cargo.toml`, `configs/*.yaml`, `LICENSE`, and `MODEL_CARD.md` at a **pinned 40-char commit SHA**.
2. **Full-Text HTML / XML:** PubMed Central (`PMC` full-text XML/HTML), `arXiv` HTML/LaTeX source, `bioRxiv` full-text HTML, and publisher open-access HTML.
3. **Local Dossiers & Kit:** Check `docs/tools.md`, `docs/tool_dossiers/*.md`, `docs/skill_comparison_bionemo.md`, and `reference/literature/INDEX.md` first so prior audits are never repeated blindly.

---

## 2. Priority Protein-Design & Structural Biology Upstream Ecosystems

> **Dual-Breadth Search Mandate (User Decision 2026-11-24):** Static external skills (e.g., Chaperone's frozen `RFD3`/`AF2` defaults) go stale fast. Every Phase 0 SOTA tool-picking sweep MUST query **BOTH Tier-1 flagship orgs** (Baker Lab/IPD/RosettaCommons, NVIDIA, Anthropic, DeepMind) **AND smaller/niche academic organizations** via topic/keyword GitHub sweeps (glycobiology, interface scoring, electrostatics/relax, solubility, ensemble docking) so specialist gems like `ReGlyco`, `GlycoShape`, and `ipSAE` are never missed.

| Ecosystem / Org | Key Repositories & Artifacts | What to Reuse vs What to Guard |
|---|---|---|
| **Baker Lab / IPD & RosettaCommons** | `RosettaCommons/foundry` (`RFdiffusion3`, `ProteinMPNN` / `LigandMPNN` / `SolubleMPNN`, `RF3`), `Chaperone` pipeline patterns | **Reuse:** Evergreen composable dataframe-block I/O patterns, `LigandMPNN`/`SolubleMPNN` CLI flags (`--bias_AA`).<br>**Guard:** NEVER copy Chaperone's static `RFD3`/`AF2` tool defaults blindly; check each checkpoint's licence separately (some IPD weights are non-commercial vs BSD/MIT code); verify exact flag names in our cloned version (`run.py` lacks `--omit_AAs`, uses `--bias_AA "C:-100,P:-100"`). |
| **NVIDIA BioNeMo** | `NVIDIA-BioNeMo/bionemo-agent-toolkit` (`boltz2-nim`, `proteinmpnn-nim`, `rfd4-proteina-nim`), `RFD4-Proteina` | **Reuse:** Parameter bounds (`recycling`, `sampling`, `step_scale`), output count checks (`n_structures == diffusion_samples`), and mandatory fold-back validation rules (`docs/skill_comparison_bionemo.md`).<br>**FORBIDDEN:** Hosted NVIDIA NIM APIs (uploads sequences/PDBs externally) and Docker/NGC containers (no Docker on `work`). |
| **Open Biomolecular Predictors** | `jwohlwend/boltz` (`Boltz-2`), `chaidiscovery/chai-lab` (`Chai-1`), `google-deepmind/alphafold3` | **Reuse:** Local `--offline` CLI modes, pre-cached weight bundles under `/data/dongli/`, multi-seed confidence diagnostics.<br>**Guard:** Disable remote MSA/template/PDB/UniProt auto-fetchers (`--offline`, never `--uniprot` / `--pdb-id` / hosted MSA servers on company targets); check `AF3` non-commercial weight terms. |
| **Smaller / Niche Academic Labs & Domain Gems (Mandatory Keyword Sweep)** | `DunbrackLab/IPSAE` (`ipSAE`), `GlycoShape/ReGlyco` (`ReGlyco`), plus active topic repos in glycobiology, interface energetics, solubility, and conformational ensembles | **Reuse:** High-precision domain scorers and steric/biophysical tools often ship from 1–5 person academic groups outside flagship orgs; always run topic-keyword GitHub searches (`created:>YYYY`, recent commits/releases) alongside org sweeps.<br>**Guard:** Verify full source code (`file:line`), numerical edge cases, offline capability, and dataset/code licences (`GlycoShape Level 2` etc.) via a Rule 6 `tool_dossier` before adoption. |
| **HuggingFace & Mirror Routing** | Model cards, `config.json`, safetensors metadata | **Guard:** Direct `huggingface.co` is blocked on `work`; all server download plans must route via `HF_ENDPOINT=https://hf-mirror.com` with `HF_HOME=/data/dongli/hf_cache` or Mac pre-fetch + `rsync` to `/data/dongli/pd/weights/`. |

---

## 3. Antigravity Customization (`agy-customizations`) & Community Skill Pinning Rules
When scouting third-party skills, workflows, hooks, or MCP servers (for `.agents/skills/`, `plugins.json`, or `mcp_config.json`):

1. **Read 100% of Executable & Instructional Surface:**
   - Read the complete `SKILL.md` plus **every file** in `scripts/`, `hooks.json`, `mcp_config.json`, `examples/`, and `references/`. Never adopt a skill after reading only its `description` or `README.md`.
2. **Pin Commit SHA & Record Provenance:**
   - Record upstream repository URL, **full 40-char git commit SHA**, retrieval date (UTC), and licence in the adapted header or dossier. Never point live agent configs at mutable `main` branches or remote URLs.
3. **Zero Untrusted Script Execution:**
   - **NEVER** run upstream `install.sh`, `setup.py`, `postinstall` npm hooks, `curl ... | sh`, or unverified binaries during scouting.
   - Strip or reject any skill/MCP server that beacons telemetry, reads `~/.ssh` / `~/.gemini/config` / environment secrets unexpectedly, or sends workspace context to third-party endpoints.
4. **Enforce Project Precedence (`CLAUDE.md` Wins Always):**
   - Antigravity loads `.agents/skills/*/SKILL.md` via progressive disclosure, while `AGENTS.md` and `CLAUDE.md` govern workspace hard rules. Any imported skill must be adapted so it obeys `/data/dongli`-only writes, `ssh work`, `0 Cys / 0 Pro`, `SASA >= 75%`, and the hard company-data egress firewall.
