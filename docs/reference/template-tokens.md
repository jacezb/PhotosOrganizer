# Folder template

Default: `{year}/{month:02}/{country|"Unknown location"}/{city|region|natural_area|"Other"}{" - " + landmark?}/{format}`

```
2024/07/Poland/Krakow - Wawel Castle/PEF/IMGP1234.PEF
2024/07/Poland/Krakow - Wawel Castle/JPG/IMGP1234.JPG
```

Tokens: `year, month, month_name, day, date, country, region, city, district, landmark, natural_area, event_name, camera, media_type, format`.
Place tokens are English. `{format}` is the upper-case extension via a configurable mapping (`jpeg→JPG`, `heif→HEIC`, `tif→TIFF`; RAW kept: `PEF`, `DNG`, …) and must be the last segment.
