# Hydrogen Documentation Style & Terminology Rules (privacy rules withdrawn 2026-11-30)

## 1. Structure & Reader-First Style
- **One-Line Bold Lead:** Open every report, `README.md`, and status message with a single bold sentence stating current status (with `UTC` date), core quantitative outcome, and next step or decision needed.
- **Biologist-First Clarity:** Give a concise one-sentence refresher the first time a specialized metric or model mode is introduced (e.g., `ipSAE`, `tmol FastRelax`, single-domain refold vs multi-domain competition).
- **Academic Humanizer Hygiene (`~/.gemini/skills/hydrogen-documentator/references/academic_humanizer.md`):**
  - Ban filler verbs and AI clichés: *delve, underscore, showcase, pivotal, testament, tapestry, seamless, realm, notably, it is worth noting*.
  - Avoid em-dashes in formal report prose; recast with colons, parentheses, commas, or crisp `< 30`-word sentences.
  - Match verb strength strictly to empirical sample size (`n` independent backbones vs `N` derived sequences); report negative results (`0` hits, collision rates) transparently.

## 2. Exact Terminology Conventions
- **"Standard ProteinMPNN" (never ambiguous "vanilla"):** When contrasting original ProteinMPNN weights (`v_48_020.pt`) against **SolubleMPNN** (`solublempnn_v_48_020.pt`), write **standard ProteinMPNN** in prose and column headers so wet-lab and external readers never confuse weight variants. (Historical filenames like `SOLUBLE_VS_VANILLA_REPORT.md` stay intact for git link stability, but prose inside documents uses *standard ProteinMPNN*.)
- **Explicit Cohort & Track Labels:**
  - MPNN / SolubleMPNN designs: `BB<NN>-<Letter>` (strictly `0 Cys`, `0 Pro`).
  - Pre-MPNN `0-Cys` RFD4 direct-AF3 designs: `RFD4-<NN><Letter>` / `rfd4raw_*` (always display `Pro` and `N-X-S/T` sequon counts explicitly in summary tables).
  - Interface-scrambled negative controls: `<ParentCode>-ctl` (monomer fold verified, interface ablated; complex binding columns marked `N/A` where unrefolded by design).

## 3. Clickable `file://` Link Format
- Every repository file referenced in Markdown reports or agent summaries MUST use GitHub-flavored Markdown with the `file://` URI scheme and basename label:
- Never use bare unlinked paths when pointing the user to key deliverables, and verify every linked path exists on disk before returning `DONE`.

## 4. `docs/HANDOFF.md` & Bilingual Handover Rules
- **`<= 80` Line Hard Ceiling:** Check `wc -l docs/HANDOFF.md` after every edit; keep total lines `<= 80` by condensing completed waves to 1 bullet each and moving older history to `docs/HANDOFF_HISTORY.md`.
- **UTC Everywhere:** All timestamps in `HANDOFF.md`, `README.md`, and `*_REPORT.md` MUST be `UTC` (`YYYY-MM-DD` or `YYYY-MM-DDTHH:MM:SSZ`).
- **Dated Verbatim User Decisions:** Log every user decision with `YYYY-MM-DD:` and quote the user's phrasing directly where possible.

## 5. Mass-Spec Notes (red lines withdrawn 2026-11-30 — MS data may appear anywhere)
- **Server Anonymity:** Refer to the compute machine solely as `work` (`/data/dongli/`). NEVER record IPv4 addresses, internal DNS hostnames, geographic location, or local server timezone offsets.
