# Helium Visual, Offline HTML5 & Inline SVG Standards

Reference standard for **He · Helium (`~/.gemini/skills/helium-html-writer/`)**, complementing `templates/design_tokens.css` and `.agents/skills/helium-html-writer/SKILL.md`.

## 1. Self-Contained Zero-CDN Architecture
- **100% Offline Execution:** Every `docs/*.html` artifact must render identically with Wi-Fi disabled. External `<script src="http...">`, `<link href="http...">`, `<img src="http...">`, Google Fonts, Tailwind/Bootstrap/Chart.js CDNs, and CSS `@import url(http...)` are strictly forbidden.
- **Validation Tool:** Always run `python3 ~/.gemini/skills/helium-html-writer/tools/validate_html.py <target.html>` (which delegates DOM, zero-CDN, and privacy checks to `~/.gemini/skills/argon-quality-auditor/tools/argon_audit.py --check-html`) before returning `DONE`.

## 2. Editorial Typography & Dual-Theme Tokens
- **Typography:** Pair Georgia serif headings (`--font-serif`) with clean system sans-serif body prose (`--font-sans`) and monospace metrics/paths/badges (`--font-mono`).
- **Light + Dark + Print Support:**
  - Import/embed `~/.gemini/skills/helium-html-writer/templates/design_tokens.css` variables.
  - Honor OS `prefers-color-scheme: dark` and support explicit `[data-theme="light"|"dark"]` toggles when interactive controls are included.
  - Include `@media print` rules hiding interactive filter chrome, expanding collapsed comparison tables, and enforcing clean page breaks (`break-inside: avoid`).

## 3. Crisp Inline SVG Diagram Engineering
- **Explicit Coordinate Math:** Declare an explicit `viewBox="0 0 W H"` with `min-width` scroll protection on narrow viewports so node labels, badges, and edge callouts never collide or clip.
- **Accessible Semantics:** Include `<title>` and `<desc>` elements inside every `<svg>` plus `role="img"` and `aria-labelledby`.
- **Directional Clarity:** Define `<marker>` arrowheads per semantic tier (governance, upstream strategy, execution builders, audit pass/fix rails) using CSS custom properties so diagrams adapt seamlessly between light and dark themes.

## 4. Scientific Data Fidelity (privacy banner withdrawn 2026-11-30)
- **Local Reference Utility Bar:** Display a top utility strip noting zero-CDN offline mode and `work (/data/dongli)` alias hygiene when presenting campaign results.
- **Exact TSV Grounding:** Read numbers directly from verified TSVs (`master_*.tsv`, `picks.tsv`, `metrics.tsv`); distinguish MPNN (`0 Cys / 0 Pro`) rows from `RFD4-*` pre-MPNN rows and `-ctl` controls; use **"standard ProteinMPNN"** rather than "vanilla".
- **No privacy red lines (2026-11-30):** server IPv4s, internal hostnames, local timezones and `MS_STANDARD` glycoform identities.
