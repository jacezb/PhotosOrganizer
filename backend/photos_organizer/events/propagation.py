"""Reverse geocoding and GPS location propagation within event groups."""

from __future__ import annotations

import json

from sqlalchemy.orm import Session, sessionmaker

from photos_organizer.config import GroupingSettings
from photos_organizer.db.models import Asset, EventGroup
from photos_organizer.geo.nominatim import NominatimClient
from photos_organizer.geo.reverse import GeoPlace, reverse_geocode_batch


def geocode_gps_assets(
    sf: sessionmaker[Session],
    *,
    nominatim: NominatimClient | None = None,
) -> int:
    """Populate country/region/city/(place) for GPS-tagged assets lacking them."""
    with sf() as s:
        targets = (
            s.query(Asset)
            .filter(
                Asset.lat.isnot(None),
                Asset.lon.isnot(None),
                (Asset.loc_source.is_(None) | (Asset.loc_source != "manual")),
                Asset.country.is_(None),
            )
            .all()
        )
        if not targets:
            return 0
        coords = [(float(a.lat), float(a.lon)) for a in targets]  # type: ignore[arg-type]
        places = reverse_geocode_batch(coords)
        for a, place in zip(targets, places, strict=True):
            a.country = place.country
            a.region = place.region
            a.city = place.city
            a.loc_source = "gps"
            if nominatim is not None and a.lat is not None and a.lon is not None:
                detail = nominatim.lookup(a.lat, a.lon)
                if detail:
                    a.country = detail.country or a.country
                    a.region = detail.region or a.region
                    a.city = detail.city or a.city
                    a.place = detail.landmark or detail.district or detail.natural_area or a.place
        s.commit()
        return len(targets)


def propagate_group_locations(
    sf: sessionmaker[Session],
    settings: GroupingSettings | None = None,
) -> dict[str, int]:
    """Propagate GPS locations to untagged assets in the same EventGroup within +-window."""
    cfg = settings or GroupingSettings()
    window_s = cfg.propagation_window_hours * 3600
    stats = {"propagated": 0, "gps_groups": 0, "llm_pending_groups": 0}

    with sf() as s:
        groups = s.query(EventGroup).order_by(EventGroup.id).all()
        for grp in groups:
            members = s.query(Asset).filter(Asset.event_group_id == grp.id).all()
            if not members:
                continue

            if all(m.loc_source == "manual" for m in members):
                grp.status = "manual"
                continue

            gps_anchors = [
                m for m in members if m.lat is not None and m.lon is not None and m.country
            ]
            if not gps_anchors:
                # If already has manual or llm location, keep status
                if any(m.loc_source == "llm" for m in members):
                    grp.status = "llm_done"
                elif any(m.loc_source == "manual" for m in members):
                    grp.status = "manual"
                else:
                    grp.status = "llm_pending"
                    stats["llm_pending_groups"] += 1
                continue

            for m in members:
                if m.loc_source in ("manual", "gps"):
                    continue
                # Find closest-in-time GPS anchor within propagation window
                best: Asset | None = None
                best_dt = window_s + 1
                for anc in gps_anchors:
                    if m.taken_at and anc.taken_at:
                        dt = abs((m.taken_at - anc.taken_at).total_seconds())
                    else:
                        dt = 0.0
                    if dt <= window_s and dt < best_dt:
                        best_dt = dt
                        best = anc
                if best is not None:
                    m.lat, m.lon = best.lat, best.lon
                    m.country, m.region, m.city, m.place = (
                        best.country,
                        best.region,
                        best.city,
                        best.place,
                    )
                    m.loc_source = "propagated"
                    stats["propagated"] += 1

            first = gps_anchors[0]
            grp.location_json = json.dumps(
                {
                    "country": first.country,
                    "region": first.region,
                    "city": first.city,
                    "place": first.place,
                }
            )
            grp.status = "gps"
            stats["gps_groups"] += 1
        s.commit()
    return stats


def place_to_dict(p: GeoPlace) -> dict[str, str | None]:
    return {
        "country": p.country,
        "region": p.region,
        "city": p.city,
        "district": p.district,
        "landmark": p.landmark,
        "natural_area": p.natural_area,
    }
