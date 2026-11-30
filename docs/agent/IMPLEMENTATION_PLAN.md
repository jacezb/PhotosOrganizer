# Implementation plan (for LLM agents)

Source design: approved plan (kept in sync here). Statuses: `☐` todo · `◐` in progress · `☑` done.
Each task heading is `### T<m>.<n> – title`; the `Status:` line is machine-checked against `PROGRESS.md`.
Every task must meet the Definition of Done in `AGENTS.md`.

Decisions: English place names; template default `{year}/{month:02}/{country}/{place}/{format}`; formats = upper-case extension
(JPEG→JPG, HEIF→HEIC); RAW incl. PEF, CR2, CR3, NEF, ARW, DNG, ORF, RW2, RAF; videos MP4/MOV; duplicates decided by user with
saved rules; LLM Gemini default (+OpenAI, Ollama); embeddings `BAAI/bge-m3`; SQLite + sqlite-vec + FTS5; originals read-only.

---
## M0 – Docs scaffold

### T0.1 – AGENTS.md, README, CHANGELOG
- Files: AGENTS.md, README.md, CHANGELOG.md
- Acceptance: files exist; AGENTS.md defines hard rules and Definition of Done
- Status: ☑ done

### T0.2 – Agent plan, progress tracker, context
- Files: docs/agent/*.md
- Acceptance: all tasks of M1–M8 listed; PROGRESS.md mirrors them
- Status: ☑ done

### T0.3 – MkDocs site skeleton + first ADRs
- Files: mkdocs.yml, docs/index.md, docs/architecture/*, docs/adr/*, docs/development.md
- Acceptance: `mkdocs build --strict` passes
- Status: ☑ done

### T0.4 – Doc check scripts
- Files: scripts/check_progress.py, scripts/check_data_model_docs.py, scripts/check.ps1
- Acceptance: `./scripts/check.ps1` passes
- Status: ☑ done

---
## M1 – Skeleton

### T1.1 – Backend project (uv, FastAPI app, health endpoint)
- Depends: T0.4 · Files: backend/pyproject.toml, backend/photos_organizer/main.py, tests
- Acceptance: `uv run pytest` passes; `/api/health` returns ok
- Status: ☑ done

### T1.2 – Settings (pydantic-settings, keyring for keys) + config docs generator
- Depends: T1.1 · Files: config.py, scripts/export_config_docs.py, docs/reference/configuration.md
- Acceptance: settings load/save; docs generated and `--check` passes
- Status: ☑ done

### T1.3 – DB models, Alembic migrations, sqlite-vec + FTS5 setup
- Depends: T1.1 · Files: db/models.py, db/vector.py, migrations/, docs/architecture/data-model.md
- Acceptance: tables per ER model created; vec + fts tables work; data-model check passes
- Status: ☑ done

### T1.4 – Job runner with stages, pause/resume/cancel, SSE progress
- Depends: T1.3 · Files: jobs/runner.py, jobs/events.py, api/routes_jobs.py
- Acceptance: test job reports progress and resumes after restart
- Status: ☑ done

### T1.5 – Frontend skeleton (Vite, React, TS, Mantine, router) + Sources screen
- Depends: T1.1 · Files: frontend/
- Acceptance: `npm run build` ok; user can add/remove source and target folders
- Status: ☑ done

---
## M2 – Scan, metadata, inventory

### T2.1 – Scanner (incremental, long paths, include/exclude)
- Depends: T1.3 · Status: ☑ done
### T2.2 – Exiftool integration (photos, RAW incl. PEF, video) and date resolution priority
- Depends: T2.1 · Status: ☑ done
### T2.3 – Asset bundles (RAW+JPEG, Live Photo, sidecars)
- Depends: T2.1 · Status: ☑ done
### T2.4 – Thumbnails cache (incl. RAW previews, video frames)
- Depends: T2.2 · Status: ☑ done
### T2.5 – Originals inventory export (CSV + robocopy script + verified move action)
- Depends: T2.2 · Status: ☑ done
### T2.6 – Test fixture generator (incl. real PEF sample) and library browse UI
- Depends: T2.4 · Status: ☑ done

---
## M3 – Duplicates

### T3.1 – SHA-256 exact duplicates
- Depends: T2.1 · Status: ☑ done
### T3.2 – Perceptual hashes (pHash/dHash) for photos and RAW previews
- Depends: T2.4 · Status: ☑ done
### T3.3 – Video keyframe hashing
- Depends: T2.4 · Status: ☑ done
### T3.4 – BK-tree near-duplicate search and union-find grouping (exact / resized / similar)
- Depends: T3.2 · Status: ☑ done
### T3.5 – Duplicate rule engine (criteria, saved rules, auto-apply)
- Depends: T3.4 · Status: ☑ done
### T3.6 – Duplicates review UI (compare, keyboard, remember-as-rule, undo)
- Depends: T3.5 · Status: ☑ done
### T3.7 – Duplicates report (CSV, XLSX, HTML)
- Depends: T3.4 · Status: ☑ done

---
## M4 – Geo and events

### T4.1 – GPS parsing/validation and offline reverse geocoding (English names)
- Depends: T2.2 · Status: ☑ done
### T4.2 – Nominatim optional + cache
- Depends: T4.1 · Status: ☑ done
### T4.3 – Event grouping (day, gap, camera, GPS jump split)
- Depends: T2.2 · Status: ☑ done
### T4.4 – GPS propagation inside groups
- Depends: T4.3, T4.1 · Status: ☑ done
### T4.5 – Events & Locations UI + Map
- Depends: T4.4 · Status: ☑ done

---
## M5 – LLM

### T5.1 – Provider interface, structured `LocationGuess`, mock provider
- Depends: T1.1 · Status: ☑ done
### T5.2 – Gemini, OpenAI, Ollama providers
- Depends: T5.1 · Status: ☑ done
### T5.3 – Representative selection (1–3 per group)
- Depends: T4.3, T2.4 · Status: ☑ done
### T5.4 – Selective analysis pipeline, caching, budget/limit, confidence review flags
- Depends: T5.2, T5.3, T4.4 · Status: ☑ done
### T5.5 – LLM UI: cost estimate, run, review, re-ask
- Depends: T5.4, T4.5 · Status: ☑ done

---
## M6 – Embeddings and search

### T6.1 – Description builder (LLM and geocode-based) and bge-m3 embedder
- Depends: T5.4 · Status: ☑ done
### T6.2 – Hybrid search (sqlite-vec + FTS5, RRF, filters)
- Depends: T6.1 · Status: ☑ done
### T6.3 – Search UI
- Depends: T6.2 · Status: ☑ done

---
## M7 – Organize

### T7.1 – Template engine with fallbacks and `{format}` mapping
- Depends: T4.4 · Status: ☑ done
### T7.2 – Sanitizer (Windows names, long paths, collisions)
- Depends: T7.1 · Status: ☑ done
### T7.3 – Copy planner (kept assets, per-format folders, free-space check)
- Depends: T7.2, T3.5 · Status: ☑ done
### T7.4 – Copy executor (verify, resume, manifest, optional XMP)
- Depends: T7.3 · Status: ☑ done
### T7.5 – Organize UI (template editor, live preview, execute)
- Depends: T7.4 · Status: ☑ done

---
## M8 – Polish

### T8.1 – Onboarding wizard and dashboard
- Depends: T7.5 · Status: ☑ done
### T8.2 – Packaging (`build.ps1`, single `uv run photos-organizer`)
- Depends: T8.1 · Status: ☑ done
### T8.3 – Playwright e2e, accessibility pass, UX review
- Depends: T8.1 · Status: ☑ done
### T8.4 – Finish user guide with screenshots and docs review
- Depends: T8.3 · Status: ☑ done
