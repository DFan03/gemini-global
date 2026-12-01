# Illustrator Memory (`<= 40` lines)

- **Design System:** `agents/helium-html/AGENT.md`, `agents/helium-html/templates/design_tokens.css`.
- **HTML Output & Sync:** Write under `/home/mini/protein-design/docs/<report>_<YYYY-MM-DD>.html`, verify with `argon_audit.py --check-html`, and `rsync` HTML + render folder to `mac:/Users/a000000/Desktop/protein-design/docs/`.
- **Recent Style Benchmarks:** `docs/wave14_morning_report_2026-11-30.html` (+ `wave14_morning_renders/`), `docs/wave12_master_plan_illustration_2026-11-29.html`, `docs/wave12_agent_kpi_report_2026-11-29.html`.
- **PyMOL Render Rule:** Winner-only `.pse`/`.png` (`1200x900`+ crisp transparent/clean bg, embedded as base64 in HTML so Mac preview works offline in one file).
