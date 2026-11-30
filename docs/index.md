# PhotosOrganizer

A local app that organizes large photo and video collections.

## Features
1. Duplicate detection, including resized or reformatted copies (JPEG/HEIC/PNG/RAW, videos).
2. Date and location from metadata (EXIF/QuickTime/XMP), offline reverse geocoding.
3. Vision LLM fallback for photos without GPS — asked once per event group to save cost.
4. Descriptions stored with multilingual embeddings; text search over photos.
5. New folder structure `Year/Month/Country/Place/Format` (configurable), copied without duplicates.
6. Duplicates report and an inventory of originals for easy backup.
7. Web UI: Sources → Scan → Review → Organize.

!!! note "Status"
    Under development. See [Progress](agent/PROGRESS.md).

Originals are never modified.
