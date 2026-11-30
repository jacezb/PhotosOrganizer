# Scanning, metadata and assets (M2)

The **scan** job (`jobs/pipeline.py`, kind `scan`) runs these steps. Every step is idempotent, so running it again only
processes what changed.

## 1. Scanner (`scanning/scanner.py`)
- Walks each source folder with `os.scandir`; Windows long paths are handled by the `\\?\` prefix (`scanning/fs.py`).
- Recognised extensions: photos (`jpg jpeg png heic heif webp tif tiff bmp gif`), RAW (`pef cr2 cr3 nef arw dng orf rw2 raf srw raw 3fr`),
  videos (`mp4 mov m4v avi mkv 3gp mts`), sidecars (`xmp aae`). Excluded names: `$RECYCLE.BIN`, `System Volume Information`, `.git`, ...
- The configured **target folder is skipped** when it lies inside a source folder.
- Fingerprint = `(path, size, mtime)`. New files are added, changed files lose their hash and metadata (so they are re-read),
  files that disappeared are removed from the DB. **Nothing is ever written to a source folder.**

## 2. Metadata (`metadata/exif.py`, `metadata/dates.py`)
- `exiftool` is run in batches (`-j -n`, UTF-8 file names via an args file). It is looked up from the `exiftool_path` setting,
  `EXIFTOOL_PATH`, `tools/exiftool-*/` in the repository, then `PATH`.
- **Date priority:** `DateTimeOriginal` → `CreateDate` (source `exif`) → QuickTime `CreationDate` / `MediaCreateDate` /
  `TrackCreateDate` (`quicktime`, UTC converted to local time) → date in the **file name** (`IMG_20240712_153012`, `PXL_…`,
  `WhatsApp Image 2024-07-12 at 15.30.12`, `2024-07-12`) → file modified time (`mtime`). `filename` and `mtime` are low confidence.
  Invalid values such as `0000:00:00` are ignored.
- **GPS:** `GPSLatitude/GPSLongitude`, or the QuickTime ISO 6709 `GPSCoordinates` string. Invalid values and `(0, 0)` ("no fix") are ignored.
- Dimensions come from `SourceImageWidth`/`ExifImageWidth`/`ImageWidth` and are swapped for rotated orientations (5–8).

## 3. Assets and bundles (`scanning/assets.py`)
An **asset** is the unit for duplicates, events and organizing. Files in the **same folder with the same stem** form one asset:
`IMGP0001.PEF` + `IMGP0001.JPG` (RAW+JPEG), `IMG_0001.HEIC` + `IMG_0001.MOV` (Live Photo), plus `.xmp`/`.aae` sidecars.
The primary file (RAW > photo > video) provides dimensions; date, camera and GPS come from the first member that has them.
Copies in other folders are separate assets (they are *duplicates*, handled in M3). A `manual` location is never overwritten.
Assets without files (after files were deleted) are removed.

## 4. Thumbnails (`scanning/images.py`)
`load_image` returns an RGB image with orientation applied: photos via Pillow (+HEIF), **RAW via the embedded preview** (rawpy,
falling back to Pillow), **video via the middle frame** (OpenCV). Thumbnails are created lazily by `GET /api/thumbs/{asset_id}`
and cached in `<data_dir>/thumbs/`.

## 5. Originals inventory (`reports/originals.py`)
At the end of every scan the app writes `<data_dir>/reports/originals_inventory.csv` (path, source, relative path, size, sha256,
kind, asset, date, duplicate status) and `move_originals_to_backup.ps1`. The script moves the listed files into one backup folder,
keeping each source folder's structure; run it with `-DryRun` first. `move_verified()` is the in-app variant and only moves files
whose copy was hash-verified (wired to the Organize screen in M7). Download links: `GET /api/reports/originals.csv` and
`GET /api/reports/originals-move-script.ps1`.

## Test fixtures
`backend/tests/fixtures/make_library.py` generates the synthetic library used by all tests (originals, resized/recompressed/PNG
copies, crops, files without EXIF, RAW+JPEG pair, sidecar, videos). The `.PEF` is a TIFF stand-in because real RAW files cannot be
synthesised; see the manual verification list for testing with a real PEF.
