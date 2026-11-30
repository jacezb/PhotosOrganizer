# Context for agents

Short "state of the system". Update when modules or invariants change.

## Current state
All milestones M0–M8 are implemented:
- Backend (`backend/photos_organizer/`): FastAPI app, SQLite WAL + `sqlite-vec` + FTS5, incremental scanner, `exiftool` metadata + date priority, asset bundles, lazy thumbnails, SHA-256 + pHash/dHash + video keyframe dedup, BK-tree + union-find + rule engine, CSV/XLSX/HTML duplicates & originals reports, offline reverse geocoding + cached Nominatim, event grouping + GPS propagation, Gemini/OpenAI/Ollama/Mock vision LLM providers with SHA-256 response cache & budget cap, `BAAI/bge-m3` / `HashingEmbedder` + hybrid RRF search, template engine (`{format}` last level) + Windows sanitizer + verified copy executor.
- Frontend (`frontend/src/`): Mantine + React + Vite + TanStack Query + Leaflet (`DashboardPage`, `SourcesPage`, `LibraryPage`, `DuplicatesPage`, `EventsPage`, `MapPage`, `SearchPage`, `OrganizePage`, `SettingsPage`, `JobsPage`).

## Invariants
- Originals are read-only; output goes only to the target folder.
- Asset = bundle (RAW+JPEG, Live Photo, sidecars). Dedup and event grouping work on assets; copying works on files.
- Location precedence: `manual` > `gps` > `propagated` > `llm`. Manual edits are never overwritten.
- Folder template last segment is `{format}`; place names are English.

## Pitfalls
- No system Python: always `uv run ...`.
- Windows: long paths (`\\?\`), reserved names (CON, NUL), trailing dots/spaces.
- QuickTime dates are UTC; convert via GPS timezone / local time.
- `exiftool` and async tests (`httpx.ASGITransport`) must run outside the command sandbox on Windows.
