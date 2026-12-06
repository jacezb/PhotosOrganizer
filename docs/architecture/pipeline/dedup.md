# Duplicate detection (M3, updated per ADR 0005)

The **dedup** job (`jobs/pipeline.py`, kind `dedup`) finds duplicates according to the user's configured criteria (`settings.dedup.enabled_criteria`):

1. **`exact_binary`** — Identical file bytes (SHA-256). If this is the only enabled criterion, perceptual hashing and visual comparison are skipped.
2. **`different_format`** — Same visual content and same `(width, height)` resolution, stored in a different binary format or encoding (e.g., JPEG ↔ PNG ↔ HEIC, or recompressed at the same resolution).
3. **`different_resolution`** — Same visual content resized to a different `(width, height)` (matching aspect ratio within `aspect_tolerance`, default 2%).
4. **`graphical_adjusted`** — Same visual content and **same geometry** (not cropped, flipped, or warped), adjusted in graphical aspects only (brightness, contrast, exposure, color grading, B&W, sharpening).

## 1. Hashing (`dedup/hashing.py`, `dedup/video_hash.py`)
- **Exact:** SHA-256 of every non-sidecar file (`compute_file_hashes`).
- **Photos & RAW:** `compute_asset_perceptual_hashes` loads an oriented RGB image (RAW uses the embedded preview), converts to 256×256 grayscale, and computes 64-bit **pHash** and **dHash**.
- **Videos:** extracts 5 keyframes (10%, 30%, 50%, 70%, 90%), computes 64-bit pHash for each, stores a bitwise-majority summary in `phash` and the packed keyframe hashes in `dhash`.

## 2. Grouping & geometry vs. graphical check (`dedup/bktree.py`, `dedup/compare.py`, `dedup/grouping.py`)
- Exact matches: assets sharing any file SHA-256 are linked as `exact_binary`.
- Photos: a **BK-tree** over `phash` queries within `phash_max_distance` (default `14`). Candidate pairs with matching aspect ratio are compared using `dedup/compare.py` on 64×64 thumbnails:
  - **Geometry similarity** (`max(ZNCC, Sobel edge correlation)`) must be ≥ `geometry_min_similarity` (default `0.75`). Crops (even same-aspect) and flips fall below this threshold and are rejected.
  - **RGB MAE** ≤ `content_max_rgb_mae` (default `12.0`) classifies as `different_format` (equal resolution) or `different_resolution` (different resolution). Higher RGB MAE classifies as `graphical_adjusted`.
- Videos: pairs whose duration differs by ≤ 2 s and mean keyframe Hamming distance ≤ 6 are linked as `different_format` or `different_resolution` (by resolution); distance in `(6, phash_max_distance]` links as `graphical_adjusted`.
- Only pairs whose `DupKind` is in `enabled_criteria` are unioned into `DupGroup` rows.

## 3. Rules, review & reports (`dedup/rules.py`, `api/routes_duplicates.py`, `reports/duplicates.py`)
- `suggest_keeper` scores group members using an ordered list of criteria (`highest_resolution`, `preferred_format`, `has_gps`, `richest_metadata`, `largest_file`, `oldest_taken`, `preferred_folder`, `shortest_path`).
- Users can confirm a keeper in the UI, optionally saving the decision as a `DupRule` with `auto_apply=True`, or undo decisions (`POST /api/duplicates/{id}/undo`).
- Exports `duplicates.csv`, `duplicates.xlsx`, and `duplicates.html` via `GET /api/reports/duplicates.{csv|xlsx|html}`.
