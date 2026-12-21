"""Tests for date resolution from EXIF, QuickTime, filename, relative path, and mtime."""

from __future__ import annotations

from datetime import datetime

import pytest

from photos_organizer.metadata.dates import date_from_filename, date_from_path, resolve_date


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("IMG_20240712_153012.jpg", datetime(2024, 7, 12, 15, 30, 12)),
        ("WhatsApp Image 2024-07-12 at 15.30.12.jpg", datetime(2024, 7, 12, 15, 30, 12)),
        ("photo_2021-08-03.jpg", datetime(2021, 8, 3)),
        ("13-07-2018_trip.jpg", datetime(2018, 7, 13)),
        ("05.04.2007_scan.jpg", datetime(2007, 4, 5)),
        ("Berek_13072018.jpg", datetime(2018, 7, 13)),
        ("Cor 05-04-07 001.jpg", datetime(2007, 4, 5)),
        ("priv iw 03-05-06.jpg", datetime(2006, 5, 3)),
        ("DSCF2015.jpg", None),
        ("IMG_2048.jpg", None),
        ("DSC02010.jpg", None),
        ("pal1.jpg", None),
    ],
)
def test_date_from_filename(name: str, expected: datetime | None) -> None:
    assert date_from_filename(name) == expected


@pytest.mark.parametrize(
    ("rel_dir", "expected"),
    [
        ("PhotoDirector/Valencia2017/2017-04-07", datetime(2017, 4, 7)),
        ("Berek 13072018", datetime(2018, 7, 13)),
        ("BergamoComo2018/100_2007", datetime(2018, 7, 20)),
        ("Z Linuxa/Pictures/Jura 06.2014", datetime(2014, 6, 1)),
        ("Z Linuxa/Pictures/2013 03 Alpbach", datetime(2013, 3, 1)),
        ("Z Linuxa/Pictures/2005_03_narty", datetime(2005, 3, 1)),
        ("Z Linuxa/Pictures/Korea - kwiecien 2011", datetime(2011, 4, 1)),
        ("Z Linuxa/Pictures/Korea - kwiecień 2011", datetime(2011, 4, 1)),
        ("Trips/2018/07", datetime(2018, 7, 1)),
        ("Trips/2018/July", datetime(2018, 7, 1)),
        ("Narty_2004", datetime(2004, 1, 1)),
        ("Z Linuxa/Pictures/zdjecia_pingwinaria2008", datetime(2008, 1, 1)),
        ("Z Linuxa/Pictures/Pieniny - Gorce", None),
        ("DCIM/100APPLE", None),
        ("", None),
    ],
)
def test_date_from_path(rel_dir: str, expected: datetime | None) -> None:
    assert date_from_path(rel_dir) == expected


def test_resolve_date_priority_chain() -> None:
    mtime = datetime(2016, 7, 9, 15, 0, 0).timestamp()

    # 1. EXIF beats everything
    dt, src = resolve_date(
        {"DateTimeOriginal": "2022:08:15 10:20:30"},
        "IMG_20200101_000000.jpg",
        mtime,
        rel_dir="Trips/2018-07-20",
    )
    assert src == "exif" and dt == datetime(2022, 8, 15, 10, 20, 30)

    # 2. Filename beats path and mtime
    dt, src = resolve_date({}, "IMG_20200101_120000.jpg", mtime, rel_dir="Trips/2018-07-20")
    assert src == "filename" and dt == datetime(2020, 1, 1, 12, 0, 0)

    # 3. Path beats mtime when no EXIF/filename date
    dt, src = resolve_date({}, "DSCF0519_.jpg", mtime, rel_dir="Z Linuxa/Pictures/Jura 06.2014")
    assert src == "path" and dt == datetime(2014, 6, 1, 0, 0, 0)

    # 4. mtime is the last resort
    dt, src = resolve_date({}, "pal1.jpg", mtime, rel_dir="Z Linuxa/Pictures")
    assert src == "mtime" and dt.year == 2016 and dt.month == 7 and dt.day == 9


def test_build_assets_drops_orphan_with_description(sf) -> None:  # type: ignore[no-untyped-def]
    from photos_organizer.db.models import Asset, Description
    from photos_organizer.scanning.assets import build_assets

    with sf() as s:
        orphan = Asset(media_kind="photo")
        s.add(orphan)
        s.flush()
        s.add(Description(asset_id=orphan.id, text="old description", origin="llm"))
        s.commit()

    stats = build_assets(sf)
    assert stats["orphans_removed"] == 1
    with sf() as s:
        assert s.query(Asset).count() == 0
        assert s.query(Description).count() == 0
