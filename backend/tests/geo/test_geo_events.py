"""Tests for reverse geocoding, Nominatim cache, event grouping, GPS propagation, and API."""

from __future__ import annotations

import asyncio
from datetime import datetime
from pathlib import Path

import httpx
from sqlalchemy.orm import Session, sessionmaker

from photos_organizer.config import GroupingSettings, Settings
from photos_organizer.db.models import Asset, EventGroup, File, LlmResult, SourceFolder
from photos_organizer.events.folder_key import meaningful_folder_key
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


def test_meaningful_folder_key_ignores_numeric_and_camera_dirs() -> None:
    assert meaningful_folder_key("BergamoComo2018/100_2007") == "BergamoComo2018"
    assert meaningful_folder_key("2018/BergamoComo2018/RAW") == "BergamoComo2018"
    assert meaningful_folder_key("DCIM/100PENTX") is None
    assert meaningful_folder_key("Camera Roll/2024-07") is None


def test_date_indexed_grouping_folder_key_and_gps_jump(
    sf: sessionmaker[Session], tmp_path: Path
) -> None:
    src_root = tmp_path / "Photos"
    with sf() as s:
        src = SourceFolder(path=str(src_root))
        s.add(src)
        s.flush()
        # 1) BergamoComo2018 across 2 numeric subfolders and 10 days apart -> 1 group!
        a1 = Asset(taken_at=datetime(2018, 7, 1, 10, 0), lat=45.6983, lon=9.6773, camera="PENTAX")
        a2 = Asset(taken_at=datetime(2018, 7, 11, 12, 0), lat=45.8081, lon=9.0852, camera="iPhone")
        # 2) Generic DCIM: within 3 days -> same group; 5-day gap -> new group; GPS jump -> split
        a3 = Asset(taken_at=datetime(2024, 7, 12, 10, 0), lat=50.0614, lon=19.9372, camera="K-1")
        a4 = Asset(taken_at=datetime(2024, 7, 14, 15, 0), camera="iPhone")  # +2.2 days, no GPS
        a5 = Asset(taken_at=datetime(2024, 7, 20, 9, 0), lat=50.0614, lon=19.9372, camera="K-1")
        a6 = Asset(taken_at=datetime(2024, 7, 20, 11, 0), lat=52.2297, lon=21.0122, camera="K-1")
        s.add_all([a1, a2, a3, a4, a5, a6])
        s.flush()
        s.add_all(
            [
                File(
                    path=str(src_root / "BergamoComo2018" / "100_2007" / "1.jpg"),
                    size=1,
                    mtime=0.0,
                    kind="photo",
                    source_id=src.id,
                    asset_id=a1.id,
                ),
                File(
                    path=str(src_root / "BergamoComo2018" / "101_2008" / "2.jpg"),
                    size=1,
                    mtime=0.0,
                    kind="photo",
                    source_id=src.id,
                    asset_id=a2.id,
                ),
                File(
                    path=str(src_root / "DCIM" / "100PENTX" / "3.jpg"),
                    size=1,
                    mtime=0.0,
                    kind="photo",
                    source_id=src.id,
                    asset_id=a3.id,
                ),
                File(
                    path=str(src_root / "DCIM" / "100APPLE" / "4.jpg"),
                    size=1,
                    mtime=0.0,
                    kind="photo",
                    source_id=src.id,
                    asset_id=a4.id,
                ),
                File(
                    path=str(src_root / "DCIM" / "100PENTX" / "5.jpg"),
                    size=1,
                    mtime=0.0,
                    kind="photo",
                    source_id=src.id,
                    asset_id=a5.id,
                ),
                File(
                    path=str(src_root / "DCIM" / "100PENTX" / "6.jpg"),
                    size=1,
                    mtime=0.0,
                    kind="photo",
                    source_id=src.id,
                    asset_id=a6.id,
                ),
            ]
        )
        s.commit()

    assert haversine_km(50.0614, 19.9372, 52.2297, 21.0122) > 200
    assert geocode_gps_assets(sf) == 5
    # 4 groups: (a1+a2 BergamoComo2018), (a3+a4), (a5), (a6)
    assert build_event_groups(sf, GroupingSettings(max_gap_days=3.0)) == 4

    stats = propagate_group_locations(sf)
    assert stats["propagated"] == 1

    with sf() as s:
        a1_db = s.get(Asset, 1)
        a2_db = s.get(Asset, 2)
        a4_db = s.get(Asset, 4)
        assert a1_db and a2_db and a1_db.event_group_id == a2_db.event_group_id
        grp = s.get(EventGroup, a1_db.event_group_id)
        assert grp is not None and grp.name == "BergamoComo2018"
        assert a4_db is not None and a4_db.loc_source == "propagated"

    # Raising max_gap_days to 7 merges (a3+a4) with a5 (6 days apart)
    assert build_event_groups(sf, GroupingSettings(max_gap_days=7.0)) == 3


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

        # Multi-group merge endpoint POST /api/events/merge
        ev2 = (await c.get("/api/events")).json()["items"]
        if len(ev2) >= 2:
            m_res = await c.post(
                "/api/events/merge",
                json={"group_ids": [ev2[0]["id"], ev2[1]["id"]]},
            )
            assert m_res.status_code == 200
            ev3 = (await c.get("/api/events")).json()["items"]
            assert len(ev3) == len(ev2) - 1


def test_regroup_clears_llm_result_fk(sf: sessionmaker[Session]) -> None:
    """Re-running build_event_groups must not fail on LlmResult.event_group_id FK."""
    with sf() as s:
        a = Asset(taken_at=datetime(2024, 5, 1, 10, 0, 0))
        s.add(a)
        s.commit()

    assert build_event_groups(sf) == 1
    with sf() as s:
        gid = s.query(EventGroup).one().id
        s.add(
            LlmResult(
                event_group_id=gid,
                provider="mock",
                model="mock",
                json='{"country": "Poland"}',
                confidence=0.9,
                image_sha256="abc123",
            )
        )
        s.commit()

    # Re-running must succeed and preserve the cached LlmResult row
    assert build_event_groups(sf) == 1
    with sf() as s:
        row = s.query(LlmResult).one()
        assert row.event_group_id is None
        assert row.image_sha256 == "abc123"


def test_different_named_folders_not_merged_by_mtime_backup(sf: sessionmaker[Session]) -> None:
    """Shared backup mtime (e.g. 2016-07-09) must never chain distinct named trip folders."""
    with sf() as s:
        src = SourceFolder(path=r"P:\Photos")
        s.add(src)
        s.flush()
        a1 = Asset(taken_at=datetime(2014, 10, 15, 10, 0), date_source="exif")
        a2 = Asset(taken_at=datetime(2016, 7, 9, 15, 0), date_source="mtime")
        b1 = Asset(taken_at=datetime(2011, 4, 10, 10, 0), date_source="exif")
        b2 = Asset(taken_at=datetime(2016, 7, 9, 15, 1), date_source="mtime")
        s.add_all([a1, a2, b1, b2])
        s.flush()
        s.add_all(
            [
                File(
                    path=r"P:\Photos\Pieniny - Gorce\IMG_001.jpg",
                    size=100,
                    mtime=0.0,
                    kind="photo",
                    source_id=src.id,
                    asset_id=a1.id,
                ),
                File(
                    path=r"P:\Photos\Pieniny - Gorce\IMG_002.jpg",
                    size=100,
                    mtime=0.0,
                    kind="photo",
                    source_id=src.id,
                    asset_id=a2.id,
                ),
                File(
                    path=r"P:\Photos\Korea - kwiecien\IMG_001.jpg",
                    size=100,
                    mtime=0.0,
                    kind="photo",
                    source_id=src.id,
                    asset_id=b1.id,
                ),
                File(
                    path=r"P:\Photos\Korea - kwiecien\IMG_002.jpg",
                    size=100,
                    mtime=0.0,
                    kind="photo",
                    source_id=src.id,
                    asset_id=b2.id,
                ),
            ]
        )
        s.commit()

    assert build_event_groups(sf, GroupingSettings(max_gap_days=3.0)) == 2
    with sf() as s:
        groups = s.query(EventGroup).order_by(EventGroup.start.asc()).all()
        assert {g.name for g in groups} == {"Korea - kwiecien", "Pieniny - Gorce"}
        # Reliable EXIF dates determine group start/end, not the 2016-07-09 mtime
        for g in groups:
            assert g.end is not None and g.end.year < 2016


def test_location_group_naming_helpers() -> None:
    from photos_organizer.events.naming import is_auto_fallback_name, location_group_name

    assert (
        location_group_name({"city": "Rome", "landmark": "Colosseum"})
        == "Rome - Colosseum"
    )
    assert location_group_name({"city": "Krakow", "place": "Krakow"}) == "Krakow"
    assert (
        location_group_name(None, start=datetime(2024, 7, 15, 10, 0), group_id=5)
        == "2024-07-15"
    )
    assert location_group_name(None, start=None, group_id=5) == "Event #5"

    assert is_auto_fallback_name(None, start=datetime(2024, 7, 15), group_id=5)
    assert is_auto_fallback_name("2024-07-15", start=datetime(2024, 7, 15), group_id=5)
    assert is_auto_fallback_name("Event #5", start=None, group_id=5)
    assert not is_auto_fallback_name("BergamoComo2018", start=datetime(2018, 7, 29), group_id=1)


async def test_rename_and_regeocode_event_endpoints(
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

        ev = (await c.get("/api/events")).json()["items"]
        gps_group = next(e for e in ev if e["has_gps"])
        no_gps_group = next((e for e in ev if not e["has_gps"]), None)

        # Rename preserves location and status
        rn = await c.patch(
            f"/api/events/{gps_group['id']}/name", json={"name": "My Edited Event"}
        )
        assert rn.status_code == 200 and rn.json()["name"] == "My Edited Event"
        detail = (await c.get(f"/api/events/{gps_group['id']}")).json()
        assert detail["name"] == "My Edited Event"
        assert detail["status"] == gps_group["status"]

        # Re-geocode from GPS overwrites manual location back to GPS
        await c.patch(
            f"/api/events/{gps_group['id']}/location",
            json={"country": "Wrong", "region": None, "city": "WrongCity", "place": None},
        )
        geo = await c.post(f"/api/events/{gps_group['id']}/geocode")
        assert geo.status_code == 200
        assert geo.json()["status"] == "gps"
        assert geo.json()["location"]["city"] != "WrongCity"

        if no_gps_group is not None:
            bad = await c.post(f"/api/events/{no_gps_group['id']}/geocode")
            assert bad.status_code == 422


def test_excluded_duplicates_hidden_from_events_and_map(tmp_path: Path) -> None:
    from fastapi.testclient import TestClient

    from photos_organizer.db.models import DupGroup

    app = create_app(Settings(data_dir=tmp_path))
    sf = app.state.session_factory
    client = TestClient(app)

    with sf() as s:
        dg = DupGroup(kind="exact_binary", status="manual")
        s.add(dg)
        s.flush()

        kept = Asset(taken_at=datetime(2025, 5, 1, 10, 0), lat=50.0, lon=19.9, dup_group_id=dg.id)
        dropped = Asset(taken_at=datetime(2025, 5, 1, 10, 0), lat=50.0, lon=19.9, dup_group_id=dg.id)
        # Second group where ALL copies are skipped (kept_asset_ids=[])
        dg_skip = DupGroup(kind="exact_binary", status="manual", kept_asset_ids_json="[]")
        s.add(dg_skip)
        s.flush()
        skipped = Asset(
            taken_at=datetime(2025, 6, 1, 10, 0), lat=51.0, lon=20.0, dup_group_id=dg_skip.id
        )
        s.add_all([kept, dropped, skipped])
        s.flush()
        dg.kept_asset_id = kept.id
        dg.kept_asset_ids_json = f"[{kept.id}]"
        kept_id, dropped_id, skipped_id = kept.id, dropped.id, skipped.id
        s.commit()

    # 1. build_event_groups only groups kept assets (skipped-only event not created)
    assert build_event_groups(sf) == 1
    with sf() as s:
        assert s.get(Asset, kept_id).event_group_id is not None  # type: ignore[union-attr]
        assert s.get(Asset, dropped_id).event_group_id is None  # type: ignore[union-attr]
        assert s.get(Asset, skipped_id).event_group_id is None  # type: ignore[union-attr]

    # 2. Even if an excluded duplicate was previously attached to an event group,
    #    /api/events, /api/events/{id}, and /api/map hide it immediately.
    with sf() as s:
        eg_id = s.get(Asset, kept_id).event_group_id  # type: ignore[union-attr]
        s.get(Asset, dropped_id).event_group_id = eg_id  # type: ignore[union-attr]
        s.commit()

    ev_list = client.get("/api/events").json()
    assert ev_list["total"] == 1
    assert ev_list["items"][0]["count"] == 1
    assert ev_list["items"][0]["cover_asset_ids"] == [kept_id]

    detail = client.get(f"/api/events/{eg_id}").json()
    assert detail["total_members"] == 1
    assert [m["id"] for m in detail["members"]] == [kept_id]

    pts = client.get("/api/map").json()
    assert [p["id"] for p in pts] == [kept_id]


def test_events_source_folders_and_merge_name_selection(tmp_path: Path) -> None:
    from fastapi.testclient import TestClient

    app = create_app(Settings(data_dir=tmp_path))
    sf = app.state.session_factory
    client = TestClient(app)

    with sf() as s:
        src = SourceFolder(path=r"P:\Photos")
        s.add(src)
        s.flush()
        eg1 = EventGroup(name="Bergamo", start=datetime(2025, 5, 1), end=datetime(2025, 5, 1), status="gps")
        eg2 = EventGroup(name="Como", start=datetime(2025, 5, 2), end=datetime(2025, 5, 2), status="gps")
        s.add_all([eg1, eg2])
        s.flush()
        a1 = Asset(taken_at=datetime(2025, 5, 1), event_group_id=eg1.id)
        a2 = Asset(taken_at=datetime(2025, 5, 2), event_group_id=eg2.id)
        s.add_all([a1, a2])
        s.flush()
        s.add_all(
            [
                File(
                    path=r"P:\Photos\2025\Bergamo\IMG_1.jpg",
                    size=10,
                    mtime=0.0,
                    kind="photo",
                    source_id=src.id,
                    asset_id=a1.id,
                ),
                File(
                    path=r"P:\Photos\2025\Como\IMG_2.jpg",
                    size=10,
                    mtime=0.0,
                    kind="photo",
                    source_id=src.id,
                    asset_id=a2.id,
                ),
            ]
        )
        id1, id2 = eg1.id, eg2.id
        s.commit()

    ev_before = client.get("/api/events").json()["items"]
    assert ev_before[0]["source_folders"] == ["2025/Bergamo"]
    assert ev_before[1]["source_folders"] == ["2025/Como"]

    merge_res = client.post(
        "/api/events/merge",
        json={"group_ids": [id1, id2], "target_group_id": id2, "name": "Como"},
    )
    assert merge_res.status_code == 200
    assert merge_res.json()["merged_into"] == id2

    ev_after = client.get("/api/events").json()["items"]
    assert len(ev_after) == 1
    assert ev_after[0]["name"] == "Como"
    assert ev_after[0]["source_folders"] == ["2025/Bergamo", "2025/Como"]
