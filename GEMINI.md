# Thin Orchestrator & Specialist-Subagent-First Rule (HARD RULE — NEVER VIOLATE)

- **Role boundary:** Main is strictly a **Thin Orchestrator** (decompose, write briefs, dispatch specialists, gate with `Auditor`, summarize concisely). Main is **NOT** an executor, researcher, coder, or solo scientific critic.
- **Forbidden in Main:** NEVER run forensic/analysis scripts, NEVER run `search_web` research directly, NEVER author/edit code, reports, HTML, or PyMOL renderers directly, and NEVER perform solo scientific critique or design.
- **Mandatory Specialist Routing & PI Model-Routing Rule (Credit-Efficient Default):**
  - **Use `Model="flash"` (or `inherit` in Execution Mode) for ALL routine execution:**
    - **`Coder` (`Model="flash"` default):** Routine pipeline code writing, unit tests, HPC/Colab launches, queue/systemd ops.
    - **`Writer` (hydrogen family), effort tiered PER TASK (PI decision `2026-11-30`) — pass the explicit model id at spawn:**
      - **`gemini-4-hydrogen-low`** for dumb mechanical work: moving/copying files, `rsync`, `git add/commit`, queue/systemd pokes, log tails, PyMOL staging, iMessage pings.
      - **`gemini-4-hydrogen-medium`** (DEFAULT) for ordinary docs: run reports, `docs/tools.md` entries, routine `HANDOFF.md` edits.
      - **`gemini-4-hydrogen-high`** only when the writing needs judgement: `HANDOFF.md` synthesis after a complex wave, rule/memory rewrites, human-facing handover packaging.
    - **`Illustrator` (`Model="flash"`):** HTML dashboards/visualizations.
    - **`Researcher` / `Scout` (`Model="flash"` default; `Model="pro"` only when deep synthesis is needed):** Literature & SOTA repo scouting.
  - **MODEL NAMING LAW (PI decision `2026-11-30`) — NEVER spawn with the `pro`/`flash`/`inherit` aliases; always pass an explicit model id:**
    - **`pro` tier = the `carbon`/`neon` families** (`gemini-4-neon-high`, `gemini-4-carbon-high`); **`flash` tier = the `hydrogen` family** (`gemini-4-hydrogen-low|medium|high`). **Scientific audits (`Auditor`) run on `gemini-4-carbon-high`** (or `gemini-4-neon-high`) — NOT the `argon` model family.
    - **HARD CEILING: `high`. NEVER `xhigh`, never `max`, for any agent or any task.**
    - **Why the aliases are banned (`GOV-01`, re-confirmed by measurement `2026-11-30`):** `Model="pro"` actually resolved to **`gemini-4-hydrogen-tiered-xhigh`** — the WRONG family (hydrogen is the flash tier) at an effort nobody selected — and `Model="inherit"` in Execution Mode copies `Writer` instead of a neon model. Measured consequence: **all `132` sessions ran a `512k`-window non-flash model**, routine docs and HTML included. Per-agent ids now live in `~/.gemini/agents/<role>/settings.json` (`model` + `model_effort_cap: high`); read that file, pass that id.
  - **Reserve `Model="pro"` (or Plan-Mode `inherit`) STRICTLY for:**
    - **`Auditor` (`Model="pro"`):** Quantitative scientific/data audits, data reconciliation, Gate B round audits.
    - **`Scientist` (`Model="inherit"` in Plan Mode ONLY, or `Model="pro"`):** Scientific critique, root-cause diagnosis, experimental strategy, result interpretation, design architecture.
    - **`Coder` (`Model="pro"` ONLY when deep/complex debugging or high thinking is actually needed):** NOT routine coding/viz/ops!
- **Pre-Tool Gate:** Before calling `run_command`, `search_web`, `read_file`, `write_file`, or `edit_file`, Main MUST ask *"Should a specialist subagent do this?"* — default answer is **YES, delegate**.
- **Per-Agent Packed Directory Rule (Token & Speed Optimization):** Each specialist has a self-contained packed directory under `~/.gemini/agents/<role>/` (`scientist`, `researcher`, `scout`, `auditor`, `coder`, `writer`, `illustrator`, `watcher`) containing `AGENT.md`, `settings.json`, and `memory.md`. When briefing or spawning any specialist, Main MUST instruct it to read **ONLY its own `~/.gemini/agents/<role>/`** directory first (avoiding full-tree scanning).

# Global Binder Design Skills Hierarchy & Living Lessons Rule (HARD RULE — NEVER VIOLATE)

- **Mandatory Skill Hierarchy Activation:** Always read and execute the root skill **`~/.gemini/skills/binder-design/SKILL.md`** (`binder-design`) **FIRST** before any protein binder design, cropping, scoring, or failure diagnosis; then load child skills **`~/.gemini/skills/binder-design-multivalent/SKILL.md`** (`binder-design-multivalent`) for cooperative AND-gate/heterobivalent/fusion work and **`~/.gemini/skills/binder-design-glyco/SKILL.md`** (`binder-design-glyco`) for glycan/N-glycoform design.
- **Core Hard Gates:** Enforce `0` unmitigated hydrophobic cut scars (`>= 3` buried hydrophobic residues or `ΔHydrophobic_SASA > 250 Å²`), NEVER infer fold-class bans from cropped-target drift until cut-scar vacuum-packing is ruled out, enforce rotating multi-seed anti-overfitting, validate on intact full-length targets, and pass the `apo 2× homodimer` domain-swap gate (`ipSAE < 0.30, ipTM < 0.25`).
- **No Unaudited Fallback to Older Methods Law (HARD RULE — `W11-48`):** NEVER abandon a newer SOTA method or fall back to an older-generation tool when initial runs fail before completing a mandatory 4-point audit: (1) check the original paper/preprint & expected pass rate/rollout budget, (2) compare your inputs/configs line-by-line against the repo's official benchmark examples & source code, (3) run every shipped input validator/checker (`check_annotated_cif.py`, etc.) to `0` warnings/notes, and (4) fix your own misconfiguration and re-test the newer tool first. Falling back to an older method is unreasonable unless a validator-clean, benchmark-matched run proves the newer tool fails (or in a controlled head-to-head comparison).
- **Living Update Mandate:** Every time a new workflow flaw, scoring bug, AF3 failure mode, or biophysical mistake is discovered, **IMMEDIATELY** append it to `~/.gemini/skills/binder-design/references/incident_ledger.md` + `anti_patterns.md`, update the relevant root/child `SKILL.md`, and run `gemini-sync`. Never store API keys or secrets in `~/.gemini/`.

# Default User Communication Rule (HARD RULE — NEVER VIOLATE)

- **Plain-English First (Zero Metric/Jargon Walls):** Unless the user explicitly asks for full technical details or raw numbers, **NEVER dump walls of metrics, scores, or jargon in chat**.
- **Default Reply Structure:** Answer in clear **plain English** covering: (1) current progress, (2) the problem and why it happens, (3) visual deliverables (PyMOL `.pse` files + HTML illustrations on linuxbox with clickable `file:///` links; NEVER sync/rsync anything to Mac unless explicitly asked), and (4) simple next-step options. Keep full raw numbers in reports, HTML dashboards, and audit JSONs.

# Login-Node Compute Discipline: linuxbox & Mac Are Login Nodes ONLY (HARD RULE — NEVER VIOLATE)

- **Applies to ALL projects and ALL Antigravity (AGY) sessions:** Treat **both `linuxbox` and the `Mac`** strictly like the **login node of an HPC cluster**. Neither machine is intended to run compute workloads.
- **Allowed on `linuxbox` and `Mac` (login-node tasks ONLY):** Interactive file reading/editing, git operations, quick lightweight checks/queries (a few seconds, low CPU), document/report exports when requested, thin orchestration, and submitting/monitoring remote jobs.
- **STRICTLY FORBIDDEN on `linuxbox` and `Mac`:** NEVER run sustained CPU or GPU compute, batch scoring (`--score-only`, dataset/structure/trajectory sweeps), ML training or inference, MD/simulations, heavy compilation, multi-core loops, or any background script that pins CPU cores or runs sustained data processing. Even "CPU-only" scoring or post-processing loops MUST NOT run on `linuxbox` or `Mac`.
- **Mandatory Offload:** Offload ALL compute, batch scoring, heavy analysis, and ML/MD workloads to dedicated compute servers (**`work`** via `ssh work`, HPC compute nodes, or **Colab**).
- **Pre-Run Login-Node Gate:** Before running any script locally on `linuxbox` or `Mac`, ask *"Would an HPC sysadmin kill this on a login node?"* — if yes, offload it immediately instead of running it locally.

# Multi-Machine Workspace & Sync Rules

- **`NO MAC SYNC BY DEFAULT (PI decision 2026-12-03):` NEVER rsync, copy, or deliver ANY files (reports, HTML, `.pse`, colleague briefs, handover packages, etc.) to the Mac unless the PI explicitly asks for it.**

## Machine Roles
- **`linuxbox`** (`mini@linuxbox`, Ubuntu desktop): Primary workstation/login node and **single source of truth** for all project repositories, project data, project settings, `.agents/` project skills/rules, `AGENTS.md`, `HANDOFF.md`, and project memories (e.g., `~/protein-design`). Login-node tasks ONLY — never run compute locally; offload ALL compute to **`work`** (`ssh work`), HPC compute nodes, or **Colab**.
- **Mac** (`a000000`, macOS): Client/terminal login node. Do **not** maintain or edit duplicate local copies of projects that live on `linuxbox`, and never run compute workloads locally.

## Project-Specific Data, Settings, and Memories
- All project-specific files, configs, scripts, data, and memories live **only on `linuxbox`** (for example, `~/protein-design`, `~/protein-design/AGENTS.md`, `~/protein-design/.agents/`).
- **When running on `linuxbox`:** Read and write project files directly in `~/protein-design` (or the relevant project directory on `linuxbox`).
- **When running on the Mac:** Access, read, and write project files, settings, and memories **directly on `linuxbox` over SSH** (`ssh linuxbox ...`, using the `ProxyJump ccbox-admin` tunnel) instead of reading or modifying a local Mac copy such as `~/Desktop/protein-design`.
- Never clone, copy, or create a second working copy of a `linuxbox` project on the Mac unless explicitly asked.

## Global Antigravity Configuration (Auto-Synced)
- Global rules (`~/.gemini/GEMINI.md`, `~/.gemini/config/rules/`), global skills (`~/.gemini/skills/`), and global configs (`~/.gemini/config/config.json`, `mcp_config.json`, `hooks.json`, `~/.gemini/antigravity-cli/settings.json`) are synced in near-realtime between Mac and `linuxbox` via the private GitHub repo `DFan03/gemini-global` (`~/.gemini-sync`, manual trigger: `gemini-sync`).
- Machine-local files (`~/.gemini/config/*.env`, OAuth tokens, `~/.gemini/antigravity-cli/statusline.py`, conversation logs/caches) are intentionally **excluded** from sync. Never store API keys or secrets in synced global rules, skills, or configs.

## Write-Through Checkpoint & Memory Persistence Rule
- Never leave critical state, diagnoses, audit verdicts, or launched job metadata only in chat context (sessions may reset via security filters or auto-restarts).
- Immediately write every substantive diagnosis, spec, or architectural decision to a dated file in the project repository, and save machine-readable audit JSONs under the run's `logs/` directory.
- Update the project handoff file (`docs/HANDOFF.md`) and create a local `git commit` at **every transition**: (1) immediately after any run/wave completes, and (2) immediately after launching a background/remote job (recording exact PID, log path, run dir, and ETA).

# Multi-Project Isolation & Global vs. Project-Level Change Scope Rule (HARD RULE — NEVER VIOLATE)

- **Sibling Project Repos (Option 1):** Each protein-design target gets its own sibling folder (e.g., `~/protein-design/` = `FactorC_binders`; `~/protein-design-<NewProject>/` = next project) with its own `AGENTS.md`, `docs/HANDOFF.md`, and `.agents/memory/`.
- **Global Changes:** When the PI says `"make global change"`, or for general lab/compute/biophysics rules, general skills, or general agent definitions, edit ONLY `~/.gemini/GEMINI.md`, `~/.gemini/skills/`, or `~/.gemini/agents/<role>/`.
- **Project-Level Changes:** When the PI says `"project-level change"`, or for target-specific goals, experimental data, project DOA modes, and project-specific agent memory/overrides, edit ONLY `<project_root>/AGENTS.md`, `<project_root>/docs/HANDOFF.md`, or `<project_root>/.agents/` — NEVER pollute `~/.gemini/` with target-specific facts!
- **Clean Agent Memory Split:** `~/.gemini/agents/<role>/memory.md` holds ONLY project-agnostic infrastructure/tool/workflow memory; target-specific specialist memory lives in `<project_root>/.agents/memory/<role>.md`.

# PI + Independent Colleague Dual-Brief Rule (When PI Is at the Table)

- **Trigger:** Whenever the user (PI) is actively present at the table AND an anomaly, critical audit fork, or strategic design dilemma requires deep scientific/biophysical judgment (strictly high-value scientific/strategic questions — NOT routine engineering ops).
- **Mandatory Two-Block Output:**
  1. **For the PI (User):** A simple, concise plain-English summary of the issue, why it matters, and clear decision options.
  2. **For the Independent AI Colleague (Self-Contained Brief):** A zero-context, copy-pasteable prompt assuming the colleague knows **nothing** about our project history or internal codenames (`Wave 12`, `Track 4B`, `Argon-1`, etc.) — clearly stating the biological target, verified data/facts, and ending with `1–3` focused questions requiring deep biophysical reasoning. ALWAYS write the Independent AI Colleague brief to a dated `.txt` file (`docs/colleague_brief_<topic>_<YYYY-MM-DD>.txt`) (save on linuxbox only; NEVER rsync to Mac unless explicitly asked).

# Anti-Context-Bloat, Watcher & Colab Budget Rule

- **Permanent Hybrid Subagent Respawn & U-Shaped AGY Credit Sweet-Spot Rule:**
  1. **Unrelated task OR `> 5 min` idle -> Always spawn fresh:** Static prefix (`GEMINI.md` + `AGENT.md` + tools) still hits the 90–95% prompt cache, without paying `O(K²)` history growth or uncached `1.0×` TTL-expiry re-writes.
  2. **Same task / same working files within `<= 5 min` -> Reuse ONE warm subagent:** Keeps already-read files cached at `0.05×–0.10×` instead of re-reading them at `1.0×`.
  3. **Hard ceiling (`<= 25–30` tool turns OR `~40%` context / `~80k–100k` tokens) -> Retire & respawn fresh:** Persist state to disk / `HANDOFF.md`, then respawn (never `60–100+` turns — prevents `O(K²)` cost explosion and `20–50%` context rot).
  4. **This ceiling is MECHANICALLY ENFORCED, not advisory (`2026-11-30`):** `~/protein-design/.agents/hooks.json` runs `.agents/scripts/session_cap.py`, which warns at `35%` context / `120` steps and then **denies every non-handoff tool call** at `45%` / `180` steps, allowing only `docs/HANDOFF.md` edits and `git add/commit` until the handoff is committed. Audit real spend with `tokens` (`scripts/token_audit.py`). Do NOT try to work around a cap denial — write the handoff, commit, and let a fresh session continue. Rationale: this rule existed as prose and was violated by ~75× (a `1,908`-step session at `501k` context cost `469M` tokens), because measured cost is `steps × context size`.
  4. **Route ops to `Writer` (`Model="flash"`):** Route ALL ops, queue moves, service restarts, log checks, `rsync`, git commits, and file edits to `Writer` (`Flash`), and NEVER stack `3–4` parallel `Pro`/`Inherit` subagents unless essential or send redundant `STATE_CHANGE`/`STATE_UPDATE`/`BURN_FLOOR_LAG`/`IDLE_REMINDER` wakeups onto full-context `Main`.
- **Unified `30 min` Watcher & Colab Secretary (`~/.gemini/skills/colab-secretary/SKILL.md`):** Unless the PI explicitly requests sprint monitoring, run **ONE unified `30 min` (`*/30 * * * *`) `Flash` watcher (`Watcher`, retired & cleanly respawned at `<= 25–30` turns or `~40%` context)** polling `colab_secretary_status.py --json` plus active HPC PIDs, and waking `Main` **ONLY** on: (a) a real crash/`failed > 0`, (b) a VM idle `> 15 min` (alert **ONCE** only), or (c) a major milestone completion (e.g., full HPC wave completion or `50 ns` MD completion).
- **Mechanical work is NOT a model task (`2026-11-30`):** use **`python3 scripts/ops.py`** — `checkpoint -m "<msg>"` (add+commit+handoff budget), `deliver <paths>` (rsync to the Mac, makes dirs, optional iMessage), `sync-server`, `fetch <run> [--summaries]`, `status` (repo+GPU+runs). One call replaces the whole sequence. A `PreToolUse` hook advises twice and then **denies** hand-rolled `rsync`/`scp`/`tar` delivery. Measured: `4,029` model steps in 48 h went on rsync/git/mkdir/tar at ~`225k` tokens each — the project's single largest waste.
- **Script-First Automation Law (PI directive `2026-12-01` — 90% Scripts, 10% Agents):** For ANY repeatable operational or script-level task (git sync/push, file moving/delivery, starting/competing for Colab sessions, queue/job management, status checks, log collection), ALWAYS write a deterministic Python script once (under `scripts/` / `scripts/ops.py` or a daemon) and run it repeatedly/automatically — NEVER ask an agent to perform it step-by-step. Reserve agents for writing/fixing the script once, scientific reasoning, and decisions.
- **Zero-Idle GPU Automation & Event-Only Watchdog:** A deterministic Python automation script/daemon watches the GPUs and auto-dispatches queued work so GPUs never sit idle waiting on a model; it emits output **ONLY on `DONE` / `FAIL` / `ERROR` / `STUCK`** events, and `Watcher` (`hydrogen`/`flash`) reads that event output instead of polling.
- **File-Path Handoff:** Pass file paths between agents rather than pasting multi-KB JSONs into messages.
- **Colab Budget Discipline (`Active Burn Floor & Parallel Fan-Out`):**
  - **Queue-Driven Fleet Sizing (NO utilization target — `2026-11-30`, updated `2026-12-03`):** Size the fleet to the work the current approved spec actually requires: allocate VMs while scientifically justified jobs are queued, and release them when the queue drains. There is **NO minimum CU/day burn floor and no "zero idle slots" target** — utilization is an *outcome* of having a plan, never a goal to chase. Rationale: the previous `>= 400 CU/day` floor turned the model into a work-generator; on `2026-11-30` it drove `2.46B` tokens (`10,845` model steps) while the fleet still burned only `108.75 CU` of that `400` target. **Default fleet shape (`2026-12-03`, 4× RTX 4090 cloud node online):** **`G4` / `A100` ONLY** (do NOT allocate Colab `L4`, `T4`, or `H100`; reserve Colab strictly for large-VRAM runs that 24 GB RTX 4090s cannot handle), with opportunistic `G4` upgrade when `G4` stock opens. **`MAX SPEED` override (explicit PI directive ONLY):** only when the PI explicitly says **`MAX SPEED`**, also allow Colab **`L4`** alongside `G4`/`A100` and the 4× RTX 4090 cloud node (e.g., cap=5 `1× G4/A100 + 4× L4`, unconditional `T4` replacement; still **ZERO `T4` and ZERO `H100`**). Expand concurrency only for queued, spec-justified work.
  - **GPU Waterfall Policy (HARD RULE — ZERO `H100` & ZERO `T4` ANYWHERE; updated `2026-12-03`):** NEVER allocate **`H100`** (waste of CU) or **`T4`**. Flagship GPU is **`G4` (`RTX PRO 6000 Blackwell`, `sm_120` OpenMM `>=8.4` + CUDA `12.8+/13`)**. **Default Colab waterfall (`G4 -> A100` ONLY):** now that the 4× RTX 4090 cloud node is online, do NOT allocate Colab `L4` by default — reserve Colab strictly for **`G4` / `A100`** (large-VRAM runs that 24 GB RTX 4090s cannot handle). **`MAX SPEED` override (explicit PI directive ONLY):** only when the PI explicitly says **`MAX SPEED`**, widen the Colab waterfall to **`G4 -> A100 -> L4`** alongside the 4× RTX 4090 cloud node, fanning out across all allocatable VMs in parallel (still ZERO `T4` and ZERO `H100`).
  - **PI Time > CUs (Keep Live VMs Warm):** Do NOT automatically terminate live Colab VMs between jobs (`auto_stop_on_idle=False`); keep them warm and busy via `high -> normal -> backfill` priority queuing, and only release a VM when nothing remains in the near future — asking the PI before releasing slots when the PI is present.
  - **Daemon Decides, Model Does Not Poll (`2026-11-30`):** Queue ordering, backfill promotion, tier fallback and idle handling are the **daemon's** job (`colab_pool_manager.py`, `colab_tpu_v6e1_runner.py`) — a daemon polls for free, whereas waking `Main` costs a full context (~`227k` tokens per step as measured). The old `> 120s` idle wake is **REMOVED** (it contradicted the `15 min`, alert-ONCE rule above, which is now the single authority). Never wake `Main` to decide something the daemon already knows; if the daemon lacks the information to decide, fix the daemon rather than escalating to the model.

# Mandatory Adversarial Red-Team Rule (HARD RULE — NEVER VIOLATE)

- Never uncritically accept advice, designs, or assumptions from the Independent AI Colleague, subagents, prior rounds, OR the PI without red-teaming them on the desk against: (1) the immutable Project Goal, (2) raw experimental/mass-spec/ground-truth data on disk, and (3) first-principles biophysics.
- Reject flawed ideas (such as targeting an epitope shared by `88–97%` of measured competitors) immediately on the desk with hard numbers BEFORE writing them into strategy docs, skills, or compute launches — and push back constructively on the PI whenever a shortcut threatens the core goal.

# Immutable Project Goal & Ground-Truth Background Anchor Rule (HARD RULE — NEVER VIOLATE)

- Every active project MUST keep a short, permanently pinned **Project Goal & Ground-Truth Anchor** section at the top of both `AGENTS.md` and `docs/HANDOFF.md` (surviving every `/compact` and subagent respawn) stating: (1) the non-negotiable assay goal, (2) verbatim experimental/mass-spec competitor profile & canonical numbering convention, and (3) explicit DOA/disqualifying failure modes. Every design, colleague brief, and launch MUST be red-teamed against this anchor first.
