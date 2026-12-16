# Cross-Project Binder / Structure / Scoring Gates (target-agnostic)

Rules promoted from individual projects; each applies unchanged to any binder or enzyme project. Numeric thresholds are set per project in `<project_root>/AGENTS.md`. Enzyme-specific counterparts: `~/.gemini/skills/enzyme-engineering/references/cross_project_gates.md`.

## Pre-Launch & Round Audits
- Never launch or commit any new GPU run, shard, wrapper, scoring change, or analysis script unaudited; every one must pass BOTH (1) an engineering/efficiency audit (code, CLI flags, shard configs, timestep/box/protocol parity, handoff race conditions and failure leaks, wall-clock balance, hardware-lane isolation) AND (2) a scientific cross-validation audit (actual outputs checked against real control datasets on disk and quote-verified literature). (origin: peptide_tag)
- After EVERY small execution/scoring round, run the round-level audit check (`argon_audit.py --check-round <summary.tsv>`) before staging winners, launching the next wave, polishing, or linking; halt scaling/promotion on `ASSAY_INVALID` (a positive control fails or a negative control passes) or `ROUND_FAILED` (0% pass rate, scaffold collapse, unfixed severe whole-complex clash, single-backbone pseudoreplication) until the root cause is diagnosed and the generator/oracle fixed; collapse/clash thresholds are set per project. (origin: factorC-binder)
- Skip routine safety audits ONLY for ops/infra/pipeline plumbing code (queue scripts, runners, rsync, systemd, HTML plumbing): rely on `pytest` + live smoke verification there; this never weakens the round-level circuit breaker or the quantitative audit of final scientific panels. (origin: factorC-binder)
- Always run a real-artifact dry test before any big run and report the dry-run results transparently, but do NOT halt waiting for a user reply once Gate-1 (`auditor`) + Gate-2 (`scientist`) audits clear the dry run under an approved goal/sprint — proceed automatically to the full run so unattended automation works while the PI is away. (origin: peptide_tag, updated 2026-12-16)
- Write each exploration/conclusion round as a self-contained external audit file, have a fresh-memory high-tier model audit it, and red-team the two sides recursively until genuine agreement. (origin: peptide_tag)

## Controls & Calibration
- Before generating production candidates, cross-validate every simulation/scoring tool against well-characterized real experimental systems; never trust an uncalibrated simulation. (origin: peptide_tag)
- Cross-validate every computational gate on ONE unified panel of real published successes, intermediates, and verified failures of the same design class: no arbitrary unrelated proteins, no per-task control cherry-picking; order gates cheapest-accurate-first by ROI; use statistical replicates (multiple AF3 seeds, independent short MD replicates); keep only metrics that clear pre-set significance and AUROC thresholds (set per project). (origin: peptide_tag)
- Maintain a diversified multi-tier wet-lab portfolio (rock-solid high-expression workhorses, compact solubilized variants, and a small fraction of aggressive shots) so each round delivers working hits reliably. (origin: peptide_tag)

## Structure-Prediction Gates
- Whole-domain pLDDT is insufficient for host-fusion predictions: also gate local host integrity (host-core RMSD, maximum strand CA displacement, internal-loop flanking CA gap, retained native H-bond fraction, zero host-tail hijack of the interface) with per-project thresholds, and always model the host's true oligomeric state (intact obligate-dimer chains); never stamp a PASS on a monomeric stand-in, and retract any such PASS. (origin: peptide_tag)

## Two-Tier Anti-Hallucination Fact-Check
- Layer 1 (every small claim, caption, table, or structure fact): a fresh-memory cheap-tier fact-checker verifies each claim directly against raw files on disk (actual chain count/IDs, exact residue numbers, exact TSV rows, exact logs) and returns a strict `AGREE` / `DISAGREE` + raw-evidence verdict BEFORE the claim reaches the PI or any HTML/report. (origin: peptide_tag)
- Layer 2 (major decisions, statistical verdicts, final order sign-off): reserve fresh-memory high-tier adversarial audits strictly for major scientific conclusions, gate selection, and final wet-lab order sign-offs. (origin: peptide_tag)
