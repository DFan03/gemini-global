---
name: helium-html-writer
description: Build self-contained, zero-CDN, publication-grade HTML5 dashboards, workflow architecture diagrams (inline SVG), and interactive scientific reports using Helium's editorial design tokens.
---

# Helium HTML Writer Skill

## Procedure
1. Read `~/.gemini/skills/helium-html-writer/references/agent_guide.md` and `~/.gemini/skills/helium-html-writer/templates/design_tokens.css`.
2. Verify all facts, names, file paths, and numbers from the caller's brief and referenced repo files.
3. Build a single self-contained `.html` file (`<!DOCTYPE html>`) with:
   - Light + dark mode CSS custom properties (`prefers-color-scheme: dark`).
   - Crisp inline SVG diagrams (properly sized `viewBox`, high-contrast labels, arrow markers, no overlapping text) for workflows and dataflow graphs.
   - Interactive Vanilla JS progressive disclosure (e.g., clickable agent cards, tab switches, or filter pills) with zero external network requests.
   - Responsive grid layout (`max-width: 1240px`) suitable for both macOS wide screens and PDF print (`@media print`).
4. Validate well-formedness (balanced tags, zero `http://`/`https://` CDN script/style imports, zero server IP/hostname strings) before returning `DONE`.
