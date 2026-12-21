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
- Event card source folders & merge name selection: `GET /api/events` now includes `source_folders` (all unique relative source folders contributing photos to each group, shown as `From:` badges on `EventsPage`), and `POST /api/events/merge` + `EventsPage` let users pick which group's name to keep (or edit it) in a merge confirmation modal.
- Filesystem folder browser (`GET /api/fs/browse`, `POST /api/fs/mkdir`, and `FolderBrowserModal.tsx`) with drive/shortcut roots, parent navigation, new-folder creation for target directories (blocking writes inside source folders), and **Browse…** buttons on Sources, Settings, and Organize.
- Step-level reset (`POST /api/reset/{step}` for `scan`, `dedup`, `events`, `llm`, `index`, `path_labels`, `organize`) and full progress reset (`POST /api/reset/all`) with FK-safe cleanup, optional checkboxes (hashes, rules, caches, sources, settings, and manifest-scoped target file deletion), active-job `409` guard, and confirmation modals (`ResetConfirmModal`) across all workflow pages, Dashboard, and Settings.
- Restart failed, interrupted, or cancelled jobs (`JobRunner.restart`, `POST /api/jobs/{job_id}/restart`, and **Restart** button with color-coded status badges on `JobsPage`).
- Multi-keep & skip-all support in duplicate review: users can select 0, 1, or multiple versions (**Skip all** / **Keep all**) in a duplicate group, persisted in `dup_group.kept_asset_ids_json` and honoured by the copy planner and reports.
- Optional LLM source-path extraction (`use_source_path_context`): batches unique relative source folders into text-only LLM requests, caches in `path_label_cache`, supports manual overrides, and inserts `{source_context}` before `{format}`.
- Previous-group history in duplicate review (`GET /api/duplicates/{id}`, **Previous (P)** / `Backspace`, **Back to previous group**) so users can return to recently resolved groups.
- Improved event grouping (`events/folder_key.py`, date-indexed `max_gap_days=3` Union-Find, `EventGroup.name`, `folder_name` LLM hint, `use_event_start_date`, 72h GPS propagation), multi-group merge (`POST /api/events/merge` + Events UI checkboxes), and optional chronological + place filename renaming (`rename_files`, `filename_template`).
- Persisted user settings across restarts in `<data_dir>/settings.json` (API keys remain in OS keyring).
- Paginated `GET /api/events/{group_id}` (`offset`/`limit`/`total_members`) and Inspect / Split modal pagination + loading state.
- Date extraction from relative folder paths (`date_source="path"`) and expanded filename patterns (`DD-MM-YYYY`, `DDMMYYYY`, `DD-MM-YY`) before falling back to file `mtime`.
- Explicit folder template editing on Organize & Settings: removed hidden `{source_context}` auto-injection (toggling source-path extraction visibly adds/removes `{source_context}` in the template), added `{place}` token, interactive keyword & syntax reference (`TemplateHelp`), and **Reset to default** buttons for folder and filename templates.

### Fixed
- Duplicates review navigation: scoped the resolved-group `history` stack strictly to the `Pending` queue so `Previous (P)` / `Next (S)` in `Auto-resolved`, `Manual`, and `All` views always navigate within the current filtered list instead of jumping to previously resolved manual groups (and in `Pending`, `Previous` steps back through skipped `index` items before entering `history`).
- Duplicates review & thumbnail caching: keyed cached thumbnails by `(path, size, mtime)` hash instead of `asset_id` across `/api/thumbs/{id}` and `dedup/grouping.py`, added versioned `thumb_url` (`?v=<hash>`) + `Cache-Control: no-cache` on unversioned thumbnail URLs to prevent stale/mismatched photos after resets, made `make_thumbnail` thread-safe on Windows with per-thread temp files, avoided `\\?\` prefix for short paths in `cv2.VideoCapture`/`rawpy.imread` with `raw.postprocess` fallback, and added a per-group image key + fallback placeholder in `DuplicatesPage.tsx`.

### Changed
- Redesigned `README.md` as a GitHub-ready project card with badges, safety guarantees, feature overview, Mermaid pipeline diagram, quick-start instructions, template examples, and collapsible reference sections.
- Inspect / Split rapid page-switching performance: made `POST /api/thumbs/batch` async and disconnect-aware (fast-pathing already-cached thumbnails and cancelling queued futures on client abort), updated `useThumbBatch` to use `150ms` debouncing, `AbortController` cancellation, and sequential top-down 16-photo chunks, and replaced Prev/Next with Mantine `<Pagination>` (60 items/page) for direct page jumping.
- Faster Inspect / Split photo loading: added `POST /api/thumbs/batch` (single SQLite query + parallel `ThreadPoolExecutor` thumbnail generation, up to 60 IDs), fast `libjpeg` `draft()` downscaling in `make_thumbnail`, and `useThumbBatch` progressive 24-photo chunking with skeleton placeholders, `decoding="async"`, and next-page prefetching in `EventsPage`.
- Floating **Merge selected / Clear** action bar (`Affix`) on `EventsPage` so multi-event merge controls stay accessible at any scroll position.
- Events, Map, and Vision AI representative selection now exclude non-kept assets from resolved duplicate groups (`dedup.rules.excluded_duplicate_asset_ids`), both during `build_event_groups` and dynamically in `GET /api/events`, `GET /api/events/{id}`, and `GET /api/map`.
- Event-based folder organization: default folder template is now `{event_name|city|region|natural_area|"Other"}` (one folder per Event group with all file formats together, no trailing `{format}` subfolder by default).
- Event groups without a meaningful source folder are auto-named by location (e.g. `Rome - Colosseum`), falling back to date or `Event #<id>`, with inline renaming (`PATCH /api/events/{id}/name`), GPS re-geocoding (`POST /api/events/{id}/geocode`), concurrent non-interrupting per-card **Ask AI again** & **Location from GPS** execution (`asyncio.to_thread` + SQLite `busy_timeout`), and persistent/separated Organize folder tree preview (`FolderTreePreview`).
- Configurable 4-criterion duplicate detection (`exact_binary`, `different_format`, `different_resolution`,
  `graphical_adjusted`) with ZNCC + Sobel geometry check rejecting crops/flips, updated Settings/Duplicates UI, and ADR 0005.
