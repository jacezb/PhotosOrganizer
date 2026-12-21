<div align="center">

# PhotosOrganizer

**A local-first web app for organizing large photo and video archives — without ever touching your originals.**

[![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](backend/pyproject.toml)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?logo=fastapi&logoColor=white)](backend/photos_organizer/main.py)
[![React 18](https://img.shields.io/badge/React-18-61DAFB?logo=react&logoColor=black)](frontend/package.json)
[![SQLite + sqlite-vec](https://img.shields.io/badge/SQLite-sqlite--vec%20%2B%20FTS5-003B57?logo=sqlite&logoColor=white)](docs/architecture/data-model.md)
[![Windows-first](https://img.shields.io/badge/Platform-Windows--first-0078D4?logo=windows&logoColor=white)](docs/development.md)
[![Local-First](https://img.shields.io/badge/Privacy-Local--First-2EA043)](#safety--privacy-guarantees)

Scan sprawling photo and video folders, detect exact and visual duplicates, group trips into events with offline geocoding and selective Vision AI, search by natural language, and copy everything cleanly into a structured folder tree.

[Features](#-key-features) · [How It Works](#-how-it-works) · [Quick Start](#-quick-start) · [Folder Templates](#-folder--filename-templates) · [Tech Stack](#-tech-stack) · [Documentation](#-documentation)

</div>

---

> [!IMPORTANT]
> **Your original files are strictly read-only.**
> PhotosOrganizer never modifies, moves, or deletes files in your source folders. Every organized file is copied into a separate target directory and verified with **SHA-256**. After verifying the output, you can optionally use the generated `originals_inventory.csv` and `move_originals_to_backup.ps1 -DryRun` script to archive originals yourself.

## ✨ Key Features

| Area | What It Does |
| :--- | :--- |
| **📂 Smart Scanning & Bundling** | Incremental scanning (`path, size, mtime` fingerprint) with Windows long-path support. Reads EXIF, QuickTime, XMP, and path/filename dates via **ExifTool** across JPEG, PNG, HEIC, TIFF, RAW (`PEF`, `DNG`, `CR2`, `CR3`, `NEF`, `ARW`, `ORF`, `RW2`, `RAF`), and MP4/MOV videos. Automatically bundles RAW+JPEG pairs, Live Photos, and sidecars. |
| **🔍 4-Criterion Duplicate Detection** | Combines SHA-256, perceptual hashes (`pHash`/`dHash`), video keyframe hashing, BK-tree search, and 64×64 ZNCC + Sobel edge geometry checks (automatically rejecting crops and flips). Toggle `exact_binary`, `different_format`, `different_resolution`, and `graphical_adjusted`. Review side-by-side with keyboard shortcuts, multi-keep / skip-all, saved auto-resolve rules, undo history, and **CSV / XLSX / HTML** reports. |
| **🗺️ Events, Offline Geocoding & Map** | Reverse-geocodes GPS coordinates offline into English country, region, and city names (`reverse_geocoder` + `pycountry`, plus optional cached Nominatim). Groups photos into events by day gap, meaningful source folders, and GPS jumps, propagating GPS within ±72h. Explore on an interactive **Leaflet Map**, rename inline, split, or merge events. |
| **🤖 Selective Vision AI & Path Context** | Optional **Gemini** (default), **OpenAI**, or local **Ollama** integration for GPS-less events. Sends only 1–3 sharp, downscaled (`1024px`), **EXIF-stripped** representative photos per group, caches answers by image SHA-256, enforces per-run request budgets, and flags low-confidence guesses. Can also extract clean labels (`{source_context}`) from messy source folder names. |
| **🔎 Hybrid Semantic Search** | Generates rich descriptions from AI + geocode metadata and indexes them with multilingual `BAAI/bge-m3` embeddings (`sqlite-vec`) + SQLite **FTS5** full-text search combined via Reciprocal Rank Fusion (RRF), with country and media-type filters. |
| **🗂️ Flexible Organize & Verified Copy** | Customize destination folders and optional chronological+place filenames, inspect a live folder tree preview, check free disk space, and execute a resumable, SHA-256 verified copy with a full `manifest.csv` audit trail. |

### 🛡️ Safety & Privacy Guarantees

- **Zero source writes:** Source folders are enforced read-only; even the built-in folder browser blocks creating directories inside source paths.
- **Credentials in OS keyring:** API keys are stored exclusively in the OS keyring (`keyring`), never in config files or source control.
- **Idempotent & resumable:** Every pipeline stage supports pause, resume, cancel, failed-job restart, and step-level or full progress resets without touching originals.

---

## 🔄 How It Works

```mermaid
flowchart LR
  A[1. Scan Sources] --> B[2. Review Duplicates]
  B --> C[3. Events & Geocode]
  C --> D[4. Vision AI<br/>optional]
  D --> E[5. Search Index]
  E --> F[6. Verified Copy]
```

| Stage | Web UI Page | Summary |
| :--- | :--- | :--- |
| **1. Scan** | **Sources** · **Library** | Add source folders, run incremental scan + ExifTool extraction, browse thumbnails, export `originals_inventory.csv`. |
| **2. Deduplicate** | **Duplicates** | Configure criteria, review groups side-by-side (`←`/`→`, `Enter`, `S`), keep 0/1/multiple copies, save auto-apply rules. |
| **3. Events & Geo** | **Events** · **Map** | Group trips, reverse-geocode GPS offline, propagate locations, inspect on Leaflet map, rename/split/merge groups. |
| **4. Vision AI** | **Events** · **Settings** | Estimate cost, run Vision AI on GPS-less events, review low-confidence results, or re-ask individual groups. |
| **5. Index** | **Search** | Build `bge-m3` + FTS5 hybrid index and search across descriptions, landmarks, dates, countries, and media types. |
| **6. Organize** | **Organize** | Edit folder/filename templates, preview the destination tree, and copy verified files with `manifest.csv`. |
| **Monitor** | **Dashboard** · **Jobs** | Track overall progress, watch live SSE job logs, restart failed jobs, or reset individual steps. |

---

## 🚀 Quick Start

### Prerequisites

- **[uv](https://docs.astral.sh/uv/)** (manages Python 3.12 automatically; no system Python required)
- **Node.js & npm** (for building or running the React frontend)
- **[ExifTool](https://exiftool.org/)** (available on `PATH`, placed in `tools/`, or configured via `exiftool_path`)

### Production Mode (single command server)

Build the frontend once, then serve both the API and UI from FastAPI:

```powershell
./scripts/build.ps1
uv run --directory backend photos-organizer
```

Open **http://127.0.0.1:8765** in your browser.

### Development Mode (hot-reload UI + API)

Starts the FastAPI backend (`:8765`) and Vite dev server (`:5173`) together:

```powershell
./scripts/dev.ps1
```

Open **http://localhost:5173** in your browser.

---

## 📁 Folder & Filename Templates

All destination path segments are configured explicitly in `folder_template` and sanitized for Windows path limits, forbidden characters, and reserved names.

**Default (one folder per Event group, all formats together):**
```text
{event_name|city|region|natural_area|"Other"}
```
```text
Target/
├── Rome - Colosseum/
│   ├── IMGP1234.PEF
│   ├── IMGP1234.JPG
│   └── VID_0001.MP4
└── BergamoComo2018/
    └── ...
```

**Classic Date / Location / Format hierarchy (configurable in Organize or Settings):**
```text
{year}/{month:02}/{country|"Unknown location"}/{city|region|natural_area|"Other"}/{format}
```
```text
Target/2024/07/Poland/Krakow - Wawel Castle/
├── PEF/IMGP1234.PEF
└── JPG/IMGP1234.JPG
```

**Optional chronological filename renaming (`rename_files`):**
```text
{date_compact}_{time_compact}_{country}_{city|event_name|place}_{orig_stem}
→ 20240715_142310_Poland_Krakow_IMGP1234.PEF
```

> [!TIP]
> See [Template Tokens Reference](docs/reference/template-tokens.md) for all supported tokens (`{year}`, `{source_context}`, `{format}`, fallback chains, and conditional literals).

---

## 🛠️ Tech Stack

| Layer | Technologies |
| :--- | :--- |
| **Backend** | Python 3.12 (`uv`), FastAPI, Uvicorn, Pydantic Settings, SQLAlchemy, Keyring, `httpx`, `tenacity` |
| **Frontend** | React 18, TypeScript, Vite, Mantine v7, TanStack Query, React Router, Leaflet |
| **Database & Search** | SQLite (WAL mode), `sqlite-vec` (`BAAI/bge-m3` via `sentence-transformers`), SQLite FTS5 |
| **Media & Geo** | ExifTool, Pillow, `pillow-heif`, `rawpy`, `imagehash`, OpenCV (`opencv-python-headless`), `reverse_geocoder`, `pycountry`, `openpyxl` |
| **Docs & Quality** | MkDocs Material, `pytest`, `ruff`, `mypy --strict`, `vitest` |

<details>
<summary><strong>⚙️ Configuration & Data Storage</strong></summary>

- **Data directory:** `~/.photos_organizer/` (stores the SQLite database, `settings.json`, and lazy thumbnail cache).
- **Environment overrides:** Nested `PHOTOS_ORGANIZER_*` environment variables (e.g., `PHOTOS_ORGANIZER_LLM__PROVIDER=ollama`).
- **API keys:** Stored in the OS keyring under service `photos-organizer` via Settings UI or `config.set_api_key`.
- Full auto-generated reference: [docs/reference/configuration.md](docs/reference/configuration.md).

</details>

<details>
<summary><strong>📦 Project Structure</strong></summary>

```text
PhotosOrganizer/
├── backend/              # FastAPI app, pipeline stages, SQLite/vec/FTS5, pytest suite
├── frontend/             # React + TypeScript + Mantine UI, vitest suite
├── docs/                 # MkDocs Material documentation, ADRs, architecture & user guide
├── scripts/              # build.ps1, dev.ps1, check.ps1, doc & OpenAPI generators
├── tools/                # Local tool binaries such as exiftool (git-ignored)
├── AGENTS.md             # Working rules & Definition of Done
└── CHANGELOG.md          # Release & unreleased change history
```

</details>

<details>
<summary><strong>🧪 Development & Verification Commands</strong></summary>

```powershell
# Backend tests, lint, and strict type check
cd backend; uv run pytest -q; uv run ruff check .; uv run mypy photos_organizer

# Frontend tests and production build
cd frontend; npm run test; npm run build

# Repository consistency & strict MkDocs build
./scripts/check.ps1

# Serve documentation locally
uv run --directory backend mkdocs serve -f ../mkdocs.yml
```

</details>

---

## 📚 Documentation

- **[User Guide](docs/user-guide/index.md)** — End-to-end walkthrough of every screen and reset/restart workflow
- **[Architecture Overview](docs/architecture/overview.md)** — Pipeline diagram, [Data Model](docs/architecture/data-model.md), and [Jobs & API](docs/architecture/jobs-and-api.md)
- **[Configuration Reference](docs/reference/configuration.md)** · **[Template Tokens](docs/reference/template-tokens.md)** · **[OpenAPI Schema](docs/reference/openapi.json)**
- **[Architecture Decision Records (ADRs)](docs/adr/0001-sqlite-sqlite-vec.md)** — Key design decisions (`0001`–`0005`)
- **[Changelog](CHANGELOG.md)** · **[Progress Tracker](docs/agent/PROGRESS.md)** · **[Development Guide](docs/development.md)** · **[Agent Rules](AGENTS.md)**
