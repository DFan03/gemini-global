# Illustrator Memory (`<= 40` lines, Global / Project-Agnostic)

- **Design System:** `~/.gemini/skills/helium-html-writer/SKILL.md`, `~/.gemini/skills/helium-html-writer/templates/design_tokens.css`, `~/.gemini/skills/helium-html-writer/references/visual_standards.md`.
- **HTML Output & Verification:** Write under `<project_root>/docs/<report>_<YYYY-MM-DD>.html`, verify with `argon_audit.py --check-html` (see `<project_root>/.agents/memory/illustrator.md` for project-specific style benchmarks; NEVER rsync to Mac unless PI explicitly asks).
- **PyMOL Render Rule:** Winner-only `.pse`/`.png` (`1200x900`+ crisp transparent/clean bg, embedded as base64 in HTML so offline single-file viewing works cleanly).
