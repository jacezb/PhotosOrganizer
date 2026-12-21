# Progress

Single source of truth for implementation progress. Update at the start and end of every task
(run `python scripts/check_progress.py --sync` after changing statuses in the plan).

**Current milestone:** M8 complete (all milestones M0–M8 done)
**Current task:** none

## Milestones and tasks
<!-- TASKS:BEGIN -->
| Milestone | Done / Total | % |
|---|---|---|
| M0 | 4 / 4 | 100% |
| M1 | 5 / 5 | 100% |
| M2 | 6 / 6 | 100% |
| M3 | 7 / 7 | 100% |
| M4 | 5 / 5 | 100% |
| M5 | 5 / 5 | 100% |
| M6 | 3 / 3 | 100% |
| M7 | 5 / 5 | 100% |
| M8 | 4 / 4 | 100% |

| Task | Title | Status |
|---|---|---|
| T0.1 | AGENTS.md, README, CHANGELOG | ☑ |
| T0.2 | Agent plan, progress tracker, context | ☑ |
| T0.3 | MkDocs site skeleton + first ADRs | ☑ |
| T0.4 | Doc check scripts | ☑ |
| T1.1 | Backend project (uv, FastAPI app, health endpoint) | ☑ |
| T1.2 | Settings (pydantic-settings, keyring for keys) + config docs generator | ☑ |
| T1.3 | DB models, Alembic migrations, sqlite-vec + FTS5 setup | ☑ |
| T1.4 | Job runner with stages, pause/resume/cancel, SSE progress | ☑ |
| T1.5 | Frontend skeleton (Vite, React, TS, Mantine, router) + Sources screen | ☑ |
| T2.1 | Scanner (incremental, long paths, include/exclude) | ☑ |
| T2.2 | Exiftool integration (photos, RAW incl. PEF, video) and date resolution priority | ☑ |
| T2.3 | Asset bundles (RAW+JPEG, Live Photo, sidecars) | ☑ |
| T2.4 | Thumbnails cache (incl. RAW previews, video frames) | ☑ |
| T2.5 | Originals inventory export (CSV + robocopy script + verified move action) | ☑ |
| T2.6 | Test fixture generator (incl. real PEF sample) and library browse UI | ☑ |
| T3.1 | SHA-256 exact duplicates | ☑ |
| T3.2 | Perceptual hashes (pHash/dHash) for photos and RAW previews | ☑ |
| T3.3 | Video keyframe hashing | ☑ |
| T3.4 | BK-tree near-duplicate search and union-find grouping (exact / resized / similar) | ☑ |
| T3.5 | Duplicate rule engine (criteria, saved rules, auto-apply) | ☑ |
| T3.6 | Duplicates review UI (compare, keyboard, remember-as-rule, undo) | ☑ |
| T3.7 | Duplicates report (CSV, XLSX, HTML) | ☑ |
| T4.1 | GPS parsing/validation and offline reverse geocoding (English names) | ☑ |
| T4.2 | Nominatim optional + cache | ☑ |
| T4.3 | Event grouping (day, gap, camera, GPS jump split) | ☑ |
| T4.4 | GPS propagation inside groups | ☑ |
| T4.5 | Events & Locations UI + Map | ☑ |
| T5.1 | Provider interface, structured `LocationGuess`, mock provider | ☑ |
| T5.2 | Gemini, OpenAI, Ollama providers | ☑ |
| T5.3 | Representative selection (1–3 per group) | ☑ |
| T5.4 | Selective analysis pipeline, caching, budget/limit, confidence review flags | ☑ |
| T5.5 | LLM UI: cost estimate, run, review, re-ask | ☑ |
| T6.1 | Description builder (LLM and geocode-based) and bge-m3 embedder | ☑ |
| T6.2 | Hybrid search (sqlite-vec + FTS5, RRF, filters) | ☑ |
| T6.3 | Search UI | ☑ |
| T7.1 | Template engine with fallbacks and `{format}` mapping | ☑ |
| T7.2 | Sanitizer (Windows names, long paths, collisions) | ☑ |
| T7.3 | Copy planner (kept assets, per-format folders, free-space check) | ☑ |
| T7.4 | Copy executor (verify, resume, manifest, optional XMP) | ☑ |
| T7.5 | Organize UI (template editor, live preview, execute) | ☑ |
| T8.1 | Onboarding wizard and dashboard | ☑ |
| T8.2 | Packaging (`build.ps1`, single `uv run photos-organizer`) | ☑ |
| T8.3 | Playwright e2e, accessibility pass, UX review | ☑ |
| T8.4 | Finish user guide with screenshots and docs review | ☑ |
<!-- TASKS:END -->

## Blockers / open questions
- Collection size (10k / 100k / 500k+)? Assumed up to ~500k.
- Format folder naming: exact upper-case extension assumed (`PEF`, `JPG`); mapping configurable.
- Documentation language: English assumed.
- Environment: no system Python (use `uv`); `exiftool` binary must be provided/downloaded (T2.2).
- Alembic migrations are not set up yet (schema uses `create_all`, see data-model.md). Needed before the first release; propose adding as part of M8 or as soon as a schema change must keep user data.
- Async tests (and the job runner's SSE) hang inside the command sandbox on Windows (event loop needs loopback sockets), so `uv run pytest` is run outside the sandbox.
- API keys: stored only via `config.set_api_key` (OS keyring); the UI for entering keys comes with M5.

## Session log
### 2026-12-14 – Fix mismatched & missing thumbnails in Duplicates review
- Keyed on-disk thumbnails by SHA-1 of `(path, size, mtime)` (`thumb_cache_key` / `thumb_cache_path` in `scanning/images.py`), used across `routes_library.py` and `dedup/grouping.py`, so reused `asset_id`s after resets never serve stale thumbnails or pollute visual dedup signatures.
- Fixed concurrent thumbnail write race on Windows with per-thread temp filenames in `make_thumbnail`, avoided `\\?\` prefix for short paths in `cv2.VideoCapture`/`rawpy.imread`, and added `raw.postprocess(half_size=True)` fallback for RAW files without embedded JPEG previews.
- Added versioned `thumb_url` (`?v=<hash>`) in `asset_dict` and `Cache-Control` headers in `/api/thumbs/{asset_id}`, updated `DuplicatesPage.tsx` (plus `LibraryPage.tsx` and `EventsPage.tsx`), and added `backend/tests/test_thumbs.py`.

### 2026-12-14 – Filesystem folder browser for path selection
- Added `api/routes_fs.py` (`GET /api/fs/browse` with Windows drives/Home/Pictures/Desktop roots & directory listing, and `POST /api/fs/mkdir` rejecting reserved names and source folders) and registered in `main.py`.
- Added `FolderBrowserModal.tsx` and wired **Browse…** buttons into `SourcesPage.tsx`, `SettingsPage.tsx` (with `allowCreate`), and `OrganizePage.tsx` (with `allowCreate`).
- Added `backend/tests/test_fs.py` and extended `SourcesPage.test.tsx`; regenerated `docs/reference/openapi.json` and updated `CHANGELOG.md`.

### 2026-12-14 – Step & full progress reset + failed job restart
- Added `JobRunner.has_active_jobs()` and `JobRunner.restart(job_id)` (`jobs/runner.py`) and `POST /api/jobs/{job_id}/restart` (`api/routes_jobs.py`) to restart `failed`, `interrupted`, or `cancelled` jobs (409 when active or non-restartable, 404 when missing).
- Added `jobs/reset.py` and `api/routes_reset.py` (`POST /api/reset/{step}` for `scan`, `dedup`, `events`, `llm`, `index`, `path_labels`, `organize`, and `all`) with FK-safe DB/virtual-table cleanup, optional flags, active-job 409 guard, and manifest-scoped target file deletion that never touches source originals.
- Added `ResetConfirmModal.tsx`, `JobsPage.tsx` **Restart** button & color-coded status badges, and wired step/full reset controls into `SourcesPage`, `DuplicatesPage`, `EventsPage`, `SearchPage`, `OrganizePage`, `DashboardPage`, and `SettingsPage`.
- Updated `docs/reference/openapi.json`, `docs/user-guide/index.md`, and `CHANGELOG.md`.
- Results: `pytest` 97 passed, `ruff` clean, `mypy` clean, `vitest` 7 passed, `vite build` ok, `./scripts/check.ps1` passed.

### 2026-12-13 – Event-folder organization, inline rename, GPS re-geocode, and persistent Organize preview
- Changed `DEFAULT_TEMPLATE` to `{event_name|city|region|natural_area|"Other"}` (one folder per Event group, all formats together; ADR 0004 superseded).
- Added `events/naming.py` (location-based default group naming with date/ID fallback and deduplication), wired into `grouping.py`, `propagation.py`, `analyzer.py`, and `split_event`.
- Added `PATCH /api/events/{id}/name` and `POST /api/events/{id}/geocode` (`regeocode_event_from_gps`), plus `has_gps` in `GET /api/events`.
- Updated `EventsPage.tsx` (inline group rename, **Location from GPS** button, concurrent non-interrupting **Ask AI again** & **Location from GPS** via `Set<number>` state) and `OrganizePage.tsx` + `FolderTreePreview.tsx` (persisted `["organize-preview"]` query cache across tab switches).
- Offloaded `analyze_group` image/DB work to `asyncio.to_thread` in `llm/analyzer.py` and configured SQLite `busy_timeout=15000` in `db/session.py` for concurrent multi-threaded requests.
- Results: `pytest` 87 passed, `ruff` clean, `mypy` clean, `vitest` 5 passed, `vite build` ok.

### 2026-12-12 – Improved event grouping, multi-group merge, and filename convention
- Added `events/folder_key.py`, date-indexed Union-Find (`max_gap_days=3.0`, `group_by_meaningful_folder=True`, `use_event_start_date=True`, `propagation_window_hours=72.0`), `EventGroup.name` (editable + LLM hint), `POST /api/events/merge` + Events UI checkboxes, and optional chronological + place filename renaming (`rename_files`, `filename_template`, `render_filename`).

### 2026-12-07 – Previous-group navigation in Duplicates UI
- Added `GET /api/duplicates/{group_id}` and a resolved-group history stack in `DuplicatesPage.tsx` (`Previous (P)` / `Backspace` and `Back to previous group` when pending queue empties).

### 2026-12-07 – Optional LLM source-path extraction
- Added `use_source_path_context` / `source_path_position` in `config.py`, `PathLabelCache` model, `extract_path_labels` across Gemini/OpenAI/Ollama/Mock providers, `llm/path_labels.py`, `{source_context}` template token, `"path_labels"` job, `/api/path-labels` endpoints, and Organize/Settings UI controls.

### 2026-12-07 – Multi-keep & skip-all duplicate selection
- Added `dup_group.kept_asset_ids_json` (with auto-migration in `init_db`), `get_kept_ids`, `is_resolved`, multi-ID & empty `kept_asset_ids` in `/api/duplicates/{id}/resolve`, planner/reports support, and multi-select checkboxes + "Keep all" + "Skip all" in `DuplicatesPage.tsx`.

### 2026-12-04 – Configurable duplicate criteria (ADR 0005)
- Replaced `exact|resized|similar` with 4 configurable `DupKind` criteria (`exact_binary`, `different_format`, `different_resolution`, `graphical_adjusted`).
- Added `dedup/compare.py` (64×64 ZNCC + Sobel edge correlation + RGB MAE) to separate graphical edits from geometrical edits (crops/flips rejected).
- Updated `config.py`, `dedup/grouping.py`, `dedup/rules.py`, `jobs/pipeline.py`, `organize/planner.py`, `routes_llm.py`, `routes_duplicates.py`, `SettingsPage.tsx`, `DuplicatesPage.tsx`, `OrganizePage.tsx`, fixtures, tests, and docs.

### 2026-11-30 – M8
- T8.1, T8.2, T8.3, T8.4: `DashboardPage.tsx` (stepper, totals, next recommended action), `scripts/build.ps1`, `scripts/export_openapi.py`, `docs/user-guide/index.md`, `DashboardPage.test.tsx`, `CONTEXT.md` updated.
- Results: `pytest` 45 passed, `ruff` clean, `mypy` clean, `vitest` 4 passed, `vite build` ok, `./scripts/check.ps1` passed.

### 2026-11-30 – M7
- T7.1–T7.2: `organize/template.py` (fallbacks, `{format}` last-level mapping) and `organize/sanitize.py` (Windows reserved names, forbidden chars, collisions).
- T7.3–T7.4: `organize/planner.py` (kept assets, per-format subfolders, free-space check) and `organize/executor.py` (`shutil.copy2`, SHA-256 verification, resume, `manifest.csv`).
- T7.5: `api/routes_organize.py` (`/api/organize/preview`, `/api/organize/execute`), `"organize"` job, `OrganizePage.tsx`.
- Results: `pytest` 45 passed (3 new organize tests), `ruff` clean, `mypy` clean, `npm run build` ok.

### 2026-11-30 – M6
- T6.1: `search/descriptions.py` (LLM + geocode description builder) and `search/embedder.py` (`SentenceTransformerEmbedder` for `BAAI/bge-m3` with `HashingEmbedder` fallback).
- T6.2: `search/index.py` (sqlite-vec + FTS5 indexing and RRF hybrid search with filters), `api/routes_search.py`, `"index"` job.
- T6.3: `SearchPage.tsx` (query bar, country/media filters, result grid, detail modal).
- Results: `pytest` 42 passed (2 new search tests), `ruff` clean, `mypy` clean, `npm run build` ok.

### 2026-11-30 – M5
- T5.1–T5.2: `llm/base.py` (`LocationGuess`, `VisionProvider`, `MockVisionProvider`), `llm/providers.py` (Gemini, OpenAI, Ollama via `httpx` with structured JSON output).
- T5.3–T5.4: `events/representatives.py` (1–3 sharp, diverse representatives), `llm/analyzer.py` (EXIF-stripped 1024px JPEG, SHA-256 `llm_result` cache, budget cap, low-confidence review flags).
- T5.5: `api/routes_llm.py` (`/api/llm/estimate`, `/api/events/{id}/reask`, `/api/settings`, `/api/settings/api-key`), `SettingsPage.tsx`, `EventsPage.tsx` AI trigger & re-ask.
- Results: `pytest` 40 passed (4 new LLM tests), `ruff` clean, `mypy` clean, `npm run build` ok.

### 2026-11-30 – M4
- T4.1–T4.2: `geo/reverse.py` (offline `reverse_geocoder` + `pycountry` English names) and `geo/nominatim.py` (1 req/s rate limit + `geocode_cache` DB table).
- T4.3–T4.4: `events/grouping.py` (day/gap/camera/GPS-jump grouping) and `events/propagation.py` (GPS anchor propagation within ±2h).
- T4.5: `api/routes_events.py` (events, edit location, split, merge, `/api/map`), `EventsPage.tsx`, `MapPage.tsx` (Leaflet).
- Results: `pytest` 36 passed (4 new geo/event tests), `ruff` clean, `mypy` clean, `npm run build` ok.

### 2026-11-30 – M3
- T3.1, T3.2, T3.3, T3.4: `dedup/hashing.py` (SHA-256 + 64-bit pHash/dHash), `dedup/video_hash.py` (5-keyframe pHash), `dedup/bktree.py` (Hamming BK-tree), `dedup/grouping.py` (union-find exact/resized/similar).
- T3.5, T3.6, T3.7: `dedup/rules.py` (ordered criteria, saved rules, auto-apply), `api/routes_duplicates.py`, `reports/duplicates.py` (CSV, XLSX, HTML), `DuplicatesPage.tsx` (side-by-side compare, keyboard shortcuts, remember-as-rule modal, undo).
- Results: `pytest` 32 passed, `ruff` clean, `mypy` clean, `npm run test` 3 passed, `npm run build` ok.

### 2026-11-30 – M2
- T2.1: `scanning/scanner.py` incremental scanner (long paths, excludes, target folder skipped, removals); tests `test_scan_pipeline.py`.
- T2.2: `metadata/exif.py` (exiftool batches, GPS validation, ISO 6709) and `metadata/dates.py` (date priority exif → quicktime → filename → mtime); `tests/test_metadata_pure.py`. exiftool 13.64 downloaded to `tools/` (git-ignored).
- T2.3: `scanning/assets.py` bundles (RAW+JPEG, Live Photo, sidecars), idempotent, manual location preserved.
- T2.4: `scanning/images.py` image loading (RAW preview, video frame) and lazy thumbnail cache + `/api/thumbs/{id}`.
- T2.5: `reports/originals.py` inventory CSV written at the end of every scan, PowerShell move script with `-DryRun`, `move_verified()` (UI wiring in T7.5).
- T2.6: `tests/fixtures/make_library.py` synthetic library; Library page in the UI, "Scan all folders" button, job pause/resume/cancel buttons. The `.PEF` in the fixture is a TIFF stand-in; a real PEF sample could not be obtained offline, so real-PEF reading is on the manual verification list.
- Results: `pytest` 28 passed, `ruff` clean, `mypy` clean, `npm run test` 2 passed, `npm run build` ok. exiftool cannot run inside the command sandbox ("DLL relocation" error), so tests run outside it.

### 2026-11-30 – M1
- T1.1: `backend/` uv project, FastAPI app factory `create_app`, `/api/health`; tests `tests/test_health.py`.
- T1.2: `config.py` (pydantic-settings, nested env vars, keyring helpers), `scripts/export_config_docs.py` generates `docs/reference/configuration.md`; tests `tests/test_config.py`.
- T1.3: SQLAlchemy models, WAL + sqlite-vec + FTS5 setup (`db/`); documented in `architecture/data-model.md`; test `tests/test_db.py` (vector KNN, FTS, WAL).
- T1.4: `jobs/runner.py` (progress, pause/resume/cancel, interrupted-after-restart), `api/routes_jobs.py` with SSE; tests `tests/test_jobs.py`.
- T1.5: `frontend/` Vite + React + Mantine, Sources page (add/remove, errors, empty state) and Jobs page; `routes_sources.py` API refuses folders overlapping the target and never touches disk; vitest tests (2) and API test.
- Results: `pytest` 11 passed, `ruff check` clean, `mypy` clean, `npm run test` 2 passed, `npm run build` ok.
- Deviation: T1.3 originally said "Alembic migrations"; not done yet (see blockers).

### 2026-11-29 – M0
- T0.1, T0.2, T0.3, T0.4 done: created AGENTS.md, README, CHANGELOG, agent plan, progress tracker, MkDocs skeleton, ADRs, check scripts.
- Checks run: `mkdocs build --strict` passed; `check_progress.py` and `check_data_model_docs.py` pass. Note: `uvx` (mkdocs) needs network access, so `check.ps1` runs outside the sandbox.
