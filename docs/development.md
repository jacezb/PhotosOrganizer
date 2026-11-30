# Development

- Python via `uv` (no system Python). Backend in `backend/`, frontend in `frontend/`, docs in `docs/`.
- Docs: `uv run --directory backend mkdocs serve -f ../mkdocs.yml` (after T1.1) or `uvx --with mkdocs-material mkdocs serve`.
- Checks: `./scripts/check.ps1`.
- Definition of Done and workflow: see `AGENTS.md`.
- Progress is tracked in `docs/agent/PROGRESS.md`; after changing a task status in the plan run `python scripts/check_progress.py --sync`.
