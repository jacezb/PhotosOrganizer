# Changelog

Format: [Keep a Changelog](https://keepachangelog.com/).

## [Unreleased]
### Added
- M0: documentation scaffold (AGENTS.md, agent plan, progress tracker, MkDocs site, ADRs, check scripts).
- M1: backend skeleton (FastAPI, `/api/health`), pydantic settings with generated config docs, SQLAlchemy models
  with sqlite-vec and FTS5, job runner with pause/resume/cancel and SSE progress, sources API, React + Mantine
  frontend with Sources and Jobs pages.
- M2: incremental scanner, exiftool metadata (EXIF/QuickTime/GPS/filename dates), asset bundles (RAW+JPEG, Live Photo,
  sidecars), thumbnails, originals inventory CSV + backup move script, Library page, synthetic test library.
- M3: duplicate detection (SHA-256, pHash/dHash, video keyframe hashes, BK-tree + union-find), rule engine with
  remember-as-rule, Duplicates review UI with keyboard shortcuts and undo, CSV/XLSX/HTML duplicates reports.
- M4: offline English reverse geocoding, optional cached Nominatim, event grouping (day/gap/camera/GPS jump),
  GPS propagation, Events & Locations UI (edit/split/merge) and Leaflet Map page.
- M5: vision LLM providers (Gemini, OpenAI, Ollama, Mock), representative photo selection, SHA-256 response cache,
  budget cap, confidence review flags, Settings page with OS keyring API key storage.
- M6: description builder (LLM + geocode), bge-m3 embedder, sqlite-vec + FTS5 hybrid RRF search with filters,
  Search UI page.
- M7: configurable folder template with `{format}` last-level mapping, Windows path sanitizer, copy planner with
  free-space check, SHA-256 verified copy executor with `manifest.csv`, Organize UI page.
- M8: Dashboard page with pipeline stepper, `scripts/build.ps1` packaging, `export_openapi.py`, complete User Guide.

### Added
- Multi-keep & skip-all support in duplicate review: users can select 0, 1, or multiple versions (**Skip all** / **Keep all**) in a duplicate group, persisted in `dup_group.kept_asset_ids_json` and honoured by the copy planner and reports.
- Optional LLM source-path extraction (`use_source_path_context`): batches unique relative source folders into text-only LLM requests, caches in `path_label_cache`, supports manual overrides, and inserts `{source_context}` before `{format}`.
- Previous-group history in duplicate review (`GET /api/duplicates/{id}`, **Previous (P)** / `Backspace`, **Back to previous group**) so users can return to recently resolved groups.
- Improved event grouping (`events/folder_key.py`, date-indexed `max_gap_days=3` Union-Find, `EventGroup.name`, `folder_name` LLM hint, `use_event_start_date`, 72h GPS propagation), multi-group merge (`POST /api/events/merge` + Events UI checkboxes), and optional chronological + place filename renaming (`rename_files`, `filename_template`).

### Changed
- Configurable 4-criterion duplicate detection (`exact_binary`, `different_format`, `different_resolution`,
  `graphical_adjusted`) with ZNCC + Sobel geometry check rejecting crops/flips, updated Settings/Duplicates UI, and ADR 0005.
