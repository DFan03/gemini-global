# Writer Memory (`<= 40` lines, Global / Project-Agnostic)

- **Repo & Checks:** Operate inside `<project_root>` (check `<project_root>/.agents/memory/writer.md` for project paths); verify handoff via `python3 ~/.gemini/skills/hydrogen-documentator/tools/check_handoff_budget.py docs/HANDOFF.md` or `python3 scripts/ops.py`.
- **Git Author (when committing locally):** `git -c user.name="Dongli Fan" -c user.email="a000000@Donglis-MacBook-Pro.local" commit ...` (NEVER push unless asked; commit ONLY requested files when Coder is editing).
- **4-Role Infra & Sync Law:** `prd-ai` = headless `agy` runspace & sole SSH bridge; `work:/data/dongli/protein-design/<project>/` = data/compute single source of truth; `cloud` = 4× RTX 4090 compute; user laptops = SSHFS clients via `ProxyJump prd-ai` (`linuxbox` retired). NEVER rsync/copy/deliver files to user laptops unless PI explicitly asks.
- **iMessage Ping:** `ssh mac "python3 ~/.gemini/skills/imessage-notify/scripts/imessage.py '...'"`.
- **Global Sync:** `~/.local/bin/gemini-sync` mirrors `GEMINI.md`, `AGENTS.md`, `skills/`, `agents/`, `config/rules/` via `~/.gemini-sync` (`DFan03/gemini-global`). Watch `.gitignore` (`*secret*`!).
- **Retired Turn Cap:** Watchers & Writer workers retire cleanly at `<= 55–60` turns.
