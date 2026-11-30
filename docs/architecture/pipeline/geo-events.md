# Geocoding and event grouping (M4)

The **events** job (`jobs/pipeline.py`, kind `events`) turns raw timestamps and GPS coordinates into grouped occasions with English place names.

## 1. Reverse geocoding (`geo/reverse.py`, `geo/nominatim.py`)
- **Offline:** `reverse_geocoder` (GeoNames cities1000, `mode=1`) + `pycountry` maps `(lat, lon)` to **English** `country`, `region`, and `city`.
- **Optional Nominatim:** when `nominatim_enabled=True`, `NominatimClient` queries OpenStreetMap (`Accept-Language: en`, rate-limited to 1 req/s) for `district`, `landmark`, and `natural_area`, caching results in the `geocode_cache` table on a ~110 m grid (`round(lat, 3), round(lon, 3)`).

## 2. Event grouping (`events/grouping.py`)
Assets sorted by `taken_at` start a new `EventGroup` when:
- the calendar day changes, or
- the gap exceeds `grouping.max_gap_hours` (default `3.0` h), or
- the camera model changes and the gap exceeds `grouping.camera_gap_minutes` (default `30.0` min).

Groups are further split if consecutive GPS-tagged assets jump more than `grouping.gps_split_km` (default `50.0` km, Haversine).

## 3. GPS propagation (`events/propagation.py`)
Untagged assets in an event group inherit the location of the closest-in-time GPS anchor within `±grouping.propagation_window_hours` (default `2.0` h, `loc_source="propagated"`). Groups with no GPS anchors are marked `llm_pending`. Manual edits (`PATCH /api/events/{id}/location`) set `loc_source="manual"` and are never overwritten.

## 4. UI & API (`api/routes_events.py`)
Users can inspect events, edit locations in English, split/merge groups, and view geotagged assets on the **Map** page (Leaflet).
