# Duplicate detection (M3)

The **dedup** job (`jobs/pipeline.py`, kind `dedup`) finds exact, resized/reformatted, and similar duplicates across photos, RAW previews, and videos.

## 1. Hashing (`dedup/hashing.py`, `dedup/video_hash.py`)
- **Exact:** SHA-256 of every non-sidecar file (`compute_file_hashes`).
- **Photos & RAW:** `compute_asset_perceptual_hashes` loads an oriented RGB image (RAW uses the embedded preview), converts to 256×256 grayscale, and computes 64-bit **pHash** and **dHash**.
- **Videos:** extracts 5 keyframes (10%, 30%, 50%, 70%, 90%), computes 64-bit pHash for each, stores a bitwise-majority summary in `phash` and the packed keyframe hashes in `dhash`.

## 2. Grouping (`dedup/bktree.py`, `dedup/grouping.py`)
- Exact matches: assets sharing any file SHA-256 are linked as `exact`.
- Photos: a **BK-tree** over `phash` queries within `similar_max_distance` (default 12). Pairs within `duplicate_max_distance` (default 6) on pHash and ≤ 10 on dHash, with matching aspect ratio (within `aspect_tolerance` 2%), are linked as `resized`; others within `similar_max_distance` are linked as `similar`.
- Videos: pairs whose duration differs by ≤ 2 s and mean keyframe Hamming distance is within threshold are linked as `resized` or `similar`.
- Union-find materializes `DupGroup` rows (`exact`, `resized`, `similar`).

## 3. Rules & review (`dedup/rules.py`, `api/routes_duplicates.py`)
- `suggest_keeper` scores group members using an ordered list of criteria: `highest_resolution`, `preferred_format`, `has_gps`, `richest_metadata`, `largest_file`, `oldest_taken`, `preferred_folder`, `shortest_path`.
- Users can confirm a keeper in the UI, optionally saving the decision as a `DupRule` with `auto_apply=True` to resolve all matching pending groups automatically. Decisions can be undone (`POST /api/duplicates/{id}/undo`).

## 4. Reports (`reports/duplicates.py`)
Exports `duplicates.csv`, `duplicates.xlsx`, and `duplicates.html` via `GET /api/reports/duplicates.{csv|xlsx|html}`.
