# Organizing and copying (M7)

The **organize** job (`jobs/pipeline.py`, kind `organize`) plans and copies kept assets into the semantic folder structure without duplicates.

## 1. Template engine (`organize/template.py`)
Default template:
```
{year}/{month:02}/{country|"Unknown location"}/{city|region|natural_area|"Other"}{" - " + landmark?}/{format}
```
Supports fallback chains (`|`), format specifiers (`:02`), optional affixes (`{" - " + landmark?}`), and `{format}` mapping (`jpeg → JPG`, `heif → HEIC`, `tif → TIFF`, RAW extensions upper-cased e.g. `PEF`, `DNG`). `{format}` is always the last level.

## 2. Windows sanitization (`organize/sanitize.py`)
Normalizes Unicode to NFC, replaces forbidden characters (`<>:"/\|?*`), prefixes reserved Windows device names (`CON`, `NUL`, …), trims trailing dots/spaces, and resolves case-insensitive filename collisions with `_2`, `_3`, …

## 3. Source-path context (`llm/path_labels.py`)
When `use_source_path_context` is enabled, unique relative source directories are sent to the configured LLM in text-only batches of 50 (`path_labels` job) and cached in `path_label_cache`. Meaningful labels (e.g. trip/occasion names) are inserted via `{source_context}` right before `{format}`; generic folders (`DCIM`, `100PENTX`, dates) yield `null` and add no subfolder. Manual edits (`origin = "manual"`) are preserved.

## 4. Planner & executor (`organize/planner.py`, `organize/executor.py`)
- Excludes non-kept duplicate assets (or all members when a group is resolved with 0 kept). RAW+JPEG and Live Photo members are placed into their respective `{format}` subfolders under the same location path; sidecars follow their primary file (and adopt its new stem when `rename_files=True`).
- Checks free disk space on the target drive before copying.
- Copies with `shutil.copy2` (preserving timestamps), verifies SHA-256 of every copied file, skips already-verified destinations on resume, and writes `manifest.csv` in `target_dir`. **Originals are never modified.**
