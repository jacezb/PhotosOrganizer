# Data model

Defined in `backend/photos_organizer/db/models.py` (SQLAlchemy). The database is a single SQLite file
(WAL mode) with the `sqlite-vec` extension and an FTS5 table. Every table and column below is checked by
`scripts/check_data_model_docs.py`.

```mermaid
erDiagram
  source_folder ||--o{ file : contains
  asset ||--o{ file : "bundles"
  dup_group ||--o{ asset : members
  event_group ||--o{ asset : members
  event_group ||--o{ llm_result : "analysed by"
  asset ||--o| description : has
  dup_rule ||--o{ dup_group : "resolved by"
```

## Tables

### source_folder
Folders the user wants scanned (read-only). Columns: `id`, `path`, `added_at`, `last_scan_at`.

### file
One physical file. Columns: `id`, `path` (unique), `size`, `mtime`, `sha256`, `kind` (`photo|video|raw|sidecar`), `meta_json` (extracted exiftool metadata, NULL = not read yet),
`source_id` (→ source_folder), `asset_id` (→ asset). The `(path, size, mtime)` triple is the incremental-scan fingerprint.

### asset
A photo or video, possibly a bundle of several files (RAW+JPEG, Live Photo). Columns: `id`, `taken_at`, `date_source`
(`exif|quicktime|filename|path|mtime`), `lat`, `lon`, `loc_source` (`gps|propagated|llm|manual`), `country`, `region`, `city`,
`place`, `width`, `height`, `camera`, `media_kind` (`photo|video`), `duration` (seconds, videos), `phash`, `dhash`, `dup_group_id`, `event_group_id`.

### dup_group
A set of duplicate assets. Columns: `id`, `kind` (`exact_binary|different_format|different_resolution|graphical_adjusted`), `kept_asset_id` (first kept asset), `kept_asset_ids_json` (JSON list when keeping one or more copies), `status`
(`pending|auto|manual`), `rule_id` (→ dup_rule).

### dup_rule
A saved rule that auto-resolves duplicate groups. Columns: `id`, `name`, `applies_to` (JSON list of kinds),
`criteria` (JSON ordered list), `auto_apply`.

### event_group
Photos taken at the same occasion. Columns: `id`, `name` (meaningful folder name or manual trip name), `start`, `end`, `location_json`, `status`
(`llm_pending|llm_done|gps|manual`).

### llm_result
Cached vision-LLM answers. Columns: `id`, `event_group_id`, `provider`, `model`, `json`, `confidence`, `image_sha256`.

### description
Text stored per asset for search. Columns: `asset_id`, `text`, `origin` (`llm|geocode|manual`).

### job
Background jobs and their progress. Columns: `id`, `kind`, `status`
(`queued|running|paused|done|failed|cancelled|interrupted`), `done`, `total`, `error`, `created_at`.

### geocode_cache
Cached Nominatim reverse-geocoding responses on a ~110 m grid. Columns: `grid_key` (PK), `json`.

### path_label_cache
Cached LLM-extracted or manually edited labels for relative source directories. Columns: `rel_dir` (PK), `label`,
`origin` (`llm|manual`), `provider`, `model`.

## Virtual tables (created in `db/session.py`)
- `vec_descriptions(asset_id, embedding float[1024])` – `sqlite-vec` KNN index for text embeddings.
- `fts_descriptions(text)` – FTS5 keyword index (rowid = asset id).

## Schema management
Tables are created with `Base.metadata.create_all` (idempotent). Alembic migrations are not set up yet
(see Blockers in `docs/agent/PROGRESS.md`).
