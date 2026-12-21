# User Guide

PhotosOrganizer is a local web application that scans your photo and video folders, finds duplicates, determines dates and places, lets you search by description, and copies everything cleanly into a semantic folder tree. **Your original files are never modified, moved, or deleted.**

## 1. Starting the app

- **Production mode (single command):**
  1. Run `./scripts/build.ps1` once to build the web UI.
  2. Run `uv run --directory backend photos-organizer` and open `http://127.0.0.1:8765`.
- **Development mode:** run `./scripts/dev.ps1` and open `http://localhost:5173`.

## 2. Step-by-step workflow

1. **Sources:** Add one or more folders containing photos/videos (JPEG, PNG, HEIC, RAW incl. PEF/DNG/CR2/NEF/ARW, MP4/MOV). Click **Scan all folders**.
   - At the end of every scan, an **originals inventory** (`originals_inventory.csv`) and a PowerShell backup script (`move_originals_to_backup.ps1`) are generated. Download them from the **Library** page.
2. **Duplicates:** Open **Duplicates** (or **Settings**), choose which duplication criteria should be active (**Exact binary match**, **Different binary format**, **Different resolution**, **Graphical adjustments** — crops/flips are always excluded), and click **Find duplicates**.
   - Review groups side-by-side (`←`/`→` to pick, `Enter` to confirm, `S` to skip). You can check **more than one** version (or click **Keep all**) to keep multiple versions, or click **Skip all** (keep 0) to exclude every copy in the group from the organized folder.
   - Click **Keep & remember as rule…** to save your criteria (e.g. highest resolution → preferred format → has GPS) and auto-resolve matching pending groups.
   - Download the duplicates report in **CSV**, **XLSX**, or **HTML**.
3. **Events & Locations:** Open **Events**, configure **Max day gap** (default `3` days) and **Group by meaningful source folder** (keeps trips like `BergamoComo2018\100_2007\` together), and click **Group events & geocode**.
   - GPS-tagged photos are reverse-geocoded offline into English country, region, and city names, and propagated to nearby untagged photos in the same event.
   - View geotagged photos on the **Map** page.
   - For groups without GPS, configure your LLM provider (Gemini, OpenAI, or local Ollama) and API key in **Settings**, then click **Ask AI** on the **Events** page. Only 1–3 representative photos per group are sent (downscaled, EXIF stripped).
   - You can rename any group inline (**Rename**), re-read its location from GPS coordinates (**Location from GPS**), edit its location manually, split a group, check 2+ groups and click **Merge selected**, or click **Ask AI again**.
4. **Search:** Open **Search**, click **Build / refresh search index**, and query by description, landmark, country, or media type.
5. **Organize & Copy:** Open **Organize**, verify the target output folder and template (default `{event_name|city|region|natural_area|"Other"}` — one folder per Event group with all file types together), optionally enable **Rename copied files with chronological + place convention** (`YYYYMMDD_HHMMSS_Country_Place_OrigStem.ext`) and/or **Use LLM to extract meaningful parts of source paths**, click **Preview folder tree**, and then **Copy files to target**.
   - A `manifest.csv` mapping every original path to its verified copy is written in the target folder.
   - After verifying the organized output, you can optionally run `move_originals_to_backup.ps1 -DryRun` to preview moving originals into a single backup directory.

## 3. Resetting progress & restarting failed jobs

- **Restart a failed job:** Open **Jobs**. Any job with status `failed`, `interrupted`, or `cancelled` shows a **Restart** button (`POST /api/jobs/{job_id}/restart`) that launches a new run of the same stage while preserving the failed job record for troubleshooting. Because all stages are idempotent, already-processed items are skipped automatically.
- **Reset an individual step:** Every step page (**Sources**, **Duplicates**, **Events** for both Events and AI results, **Search**, and **Organize** for both Path Labels and Organize) provides a **Reset** button with a confirmation dialog and step-specific options (for example, keeping or clearing cached hashes/rules, or opting in to delete copied files listed in `manifest.csv`).
- **Reset all progress (start from scratch):** Click **Reset all progress** on the **Dashboard** or in **Settings → Danger zone** to clear all scanned data, duplicates, events, AI results, search index, caches, thumbnails, reports, and job history. Original files in source folders are never modified, moved, or deleted.

