"""Tests for reverse geocoding, Nominatim cache, event grouping, GPS propagation, and API."""

from __future__ import annotations

import asyncio
from datetime import datetime
from pathlib import Path

import httpx
from sqlalchemy.orm import Session, sessionmaker

from photos_organizer.config import Settings
from photos_organizer.db.models import Asset, EventGroup
from photos_organizer.events.grouping import build_event_groups, haversine_km
from photos_organizer.events.propagation import geocode_gps_assets, propagate_group_locations
from photos_organizer.geo.nominatim import NominatimClient
from photos_organizer.geo.reverse import reverse_geocode_batch
from photos_organizer.main import create_app


def test_offline_reverse_geocode_english_names() -> None:
    places = reverse_geocode_batch([(50.0614, 19.9372), (41.9028, 12.4964)])
    assert len(places) == 2
    assert places[0].country == "Poland"
    assert places[0].city and "krak" in places[0].city.lower()
    assert places[1].country == "Italy"
    assert places[1].city and "rom" in places[1].city.lower()


def test_nominatim_cache_hits_db_on_second_call(sf: sessionmaker[Session]) -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(
            200,
            json={
                "address": {
                    "country": "Poland",
                    "state": "Lesser Poland Voivodeship",
                    "city": "Krakow",
                    "suburb": "Old Town",
                    "tourism": "Wawel Castle",
                }
            },
        )

    client = NominatimClient(sf, min_interval_s=0.0, transport=httpx.MockTransport(handler))
    p1 = client.lookup(50.0540, 19.9352)
    p2 = client.lookup(50.0541, 19.9353)  # same ~110m grid cell -> cached
    assert calls == 1
    assert p1 is not None and p1.landmark == "Wawel Castle" and p1.district == "Old Town"
    assert p2 == p1


def test_event_grouping_splits_on_gap_camera_and_gps_jump(
    sf: sessionmaker[Session],
) -> None:
    with sf() as s:
        # Group 1: same day, same camera, < 3h gap, second photo has no GPS -> propagated
        a1 = Asset(
            taken_at=datetime(2024, 7, 12, 10, 0), lat=50.0614, lon=19.9372, camera="PENTAX K-1"
        )
        a2 = Asset(taken_at=datetime(2024, 7, 12, 11, 15), camera="PENTAX K-1")
        # Group 2: same day, > 3h gap
        a3 = Asset(taken_at=datetime(2024, 7, 12, 16, 0), camera="PENTAX K-1")
        # Group 3: different camera, 45m gap (> 30m)
        a4 = Asset(taken_at=datetime(2024, 7, 12, 16, 45), camera="iPhone 15")
        # Group 4 & 5: same day, close in time, but GPS jump > 50 km (Krakow -> Warsaw)
        a5 = Asset(taken_at=datetime(2024, 7, 13, 9, 0), lat=50.0614, lon=19.9372, camera="K-1")
        a6 = Asset(taken_at=datetime(2024, 7, 13, 10, 0), lat=52.2297, lon=21.0122, camera="K-1")
        s.add_all([a1, a2, a3, a4, a5, a6])
        s.commit()

    assert haversine_km(50.0614, 19.9372, 52.2297, 21.0122) > 200
    assert geocode_gps_assets(sf) == 3
    n = build_event_groups(sf)
    assert n == 5

    stats = propagate_group_locations(sf)
    assert stats["propagated"] == 1
    assert stats["gps_groups"] >= 3

    with sf() as s:
        a2_db = s.get(Asset, 2)
        assert a2_db is not None
        assert a2_db.loc_source == "propagated" and a2_db.country == "Poland"
        assert s.query(EventGroup).count() == 5


async def test_events_api_edit_split_merge_and_map(
    library: dict[str, Path], tmp_path: Path
) -> None:
    root = library["A"].parent.parent
    app = create_app(Settings(data_dir=tmp_path / "data"))
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        await c.post("/api/sources", json={"path": str(root)})
        for kind in ("scan", "events"):
            r = await c.post("/api/jobs", json={"kind": kind})
            jid = r.json()["id"]
            for _ in range(120):
                jobs = (await c.get("/api/jobs")).json()["jobs"]
                job = next(j for j in jobs if j["id"] == jid)
                if job["status"] not in ("running", "queued"):
                    break
                await asyncio.sleep(0.15)
            assert job["status"] == "done", job

        ev = (await c.get("/api/events")).json()
        assert ev["total"] >= 3
        # Check map points
        pts = (await c.get("/api/map")).json()
        assert len(pts) >= 3

        # Pick a group with >=2 members to test edit, split, merge
        multi = next(e for e in ev["items"] if e["count"] >= 2)
        detail = (await c.get(f"/api/events/{multi['id']}")).json()
        first_member_id = detail["members"][0]["id"]

        upd = await c.patch(
            f"/api/events/{multi['id']}/location",
            json={
                "country": "Poland",
                "region": "Lesser Poland",
                "city": "Krakow",
                "place": "Main Square",
            },
        )
        assert upd.status_code == 200 and upd.json()["status"] == "manual"

        sp = await c.post(f"/api/events/{multi['id']}/split", json={"asset_ids": [first_member_id]})
        assert sp.status_code == 200
        new_gid = sp.json()["new_group_id"]

        mg = await c.post(f"/api/events/{new_gid}/merge", json={"target_group_id": multi["id"]})
        assert mg.status_code == 200 and mg.json()["merged_into"] == multi["id"]
