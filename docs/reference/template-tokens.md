# Folder template

Default: `{year}/{month:02}/{country|"Unknown location"}/{city|region|natural_area|"Other"}{" - " + landmark?}/{format}`

```
2024/07/Poland/Krakow - Wawel Castle/PEF/IMGP1234.PEF
2024/07/Poland/Krakow - Wawel Castle/JPG/IMGP1234.JPG
```

Tokens: `year, month, month_name, day, date, date_compact, time_compact, orig_stem, country, region, city, district, landmark, place, natural_area, event_name, camera, media_type, source_context, format`.
Place tokens are English. `{format}` is the upper-case extension via a configurable mapping (`jpeg→JPG`, `heif→HEIC`, `tif→TIFF`; RAW kept: `PEF`, `DNG`, …) and must be the last segment.
When `grouping.use_event_start_date` is enabled, `{year}` and `{month}` use the event group's start date so multi-month trips stay in one folder; `date_compact` (`YYYYMMDD`) and `time_compact` (`HHMMSS`) always use the photo's own timestamp.
Every destination path segment is configured explicitly in `folder_template` (no hidden folders are injected). Toggling **"Use LLM to extract meaningful parts of source paths"** in the UI visibly inserts or removes `{source_context}` in `folder_template`, and you can move, combine (e.g. `{city|source_context|"Other"}`), or reset the template to its default at any time.

## Filename convention (optional)
When `rename_files` is enabled, copied files are renamed using `filename_template` (default `{date_compact}_{time_compact}_{country}_{city|event_name|place}_{orig_stem}`) so alphabetical sorting equals exact chronological order while preserving RAW+JPEG and sidecar stems.
