# Geocoding and event grouping (M4, updated)

The **events** job (`jobs/pipeline.py`, kind `events`) turns raw timestamps, source paths, and GPS coordinates into grouped occasions with English place names.

## 1. Reverse geocoding (`geo/reverse.py`, `geo/nominatim.py`)
- **Offline:** `reverse_geocoder` (GeoNames cities1000, `mode=1`) + `pycountry` maps `(lat, lon)` to **English** `country`, `region`, and `city`.
- **Optional Nominatim:** when `nominatim_enabled=True`, `NominatimClient` queries OpenStreetMap (`Accept-Language: en`, rate-limited to 1 req/s) for `district`, `landmark`, and `natural_area`, caching results in the `geocode_cache` table on a ~110 m grid (`round(lat, 3), round(lon, 3)`).

## 2. Event grouping (`events/folder_key.py`, `events/grouping.py`)
Uses a date-indexed Union-Find over all assets:
1. **Date proximity:** all dated assets are sorted by `taken_at`, and consecutive pairs within `grouping.max_gap_days` (default `3.0` days) are unioned together across all source folders.
2. **Meaningful source folder:** when `grouping.group_by_meaningful_folder=True`, each asset's deepest non-noise ancestor segment (ignoring numeric/date/camera folders like `100_2007`, `DCIM`, `100PENTX`, or using `path_label_cache`) is extracted, and assets sharing the same meaningful folder (e.g. `BergamoComo2018`) are unioned into one group (`EventGroup.name`).
3. **GPS jump split:** groups without a single shared meaningful folder are split on consecutive GPS jumps > `grouping.gps_split_km` (default `50.0` km).

## 3. GPS propagation (`events/propagation.py`)
Untagged assets in an event group inherit the location of the closest-in-time GPS anchor within `±grouping.propagation_window_hours` (default `72.0` h, `loc_source="propagated"`). Groups with no GPS anchors are marked `llm_pending`. Manual edits (`PATCH /api/events/{id}/location`) set `loc_source="manual"` and are never overwritten.

## 4. UI & API (`api/routes_events.py`)
Users can adjust `max_gap_days` and `group_by_meaningful_folder`, edit event names/locations, split a group, **merge 2+ selected groups** (`POST /api/events/merge`), and view geotagged assets on the **Map** page (Leaflet).
