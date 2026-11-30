"""Scanner, metadata, bundles, inventory and thumbnails on the synthetic library.

These tests run exiftool; run them outside the Windows command sandbox.
"""

from __future__ import annotations

import csv
import hashlib
from collections.abc import Callable
from pathlib import Path

import pytest
from sqlalchemy.orm import Session, sessionmaker

from photos_organizer.db.models import Asset, File
from photos_organizer.metadata.exif import find_exiftool
from photos_organizer.reports.originals import move_verified, write_inventory, write_move_script
from photos_organizer.scanning.assets import build_assets, extract_metadata
from photos_organizer.scanning.images import make_thumbnail
from photos_organizer.scanning.scanner import scan_source


def snapshot(root: Path) -> dict[str, str]:
    return {
        str(p): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


@pytest.fixture
def scanned(
    library: dict[str, Path], sf: sessionmaker[Session], add_source: Callable[[Path], int]
) -> sessionmaker[Session]:
    root = library["A"].parent.parent
    sid = add_source(root)
    scan_source(sf, sid)
    extract_metadata(sf, find_exiftool())
    build_assets(sf)
    return sf


def asset_of(sf: sessionmaker[Session], path: Path) -> Asset:
    with sf() as s:
        f = s.query(File).filter(File.path == str(path)).one()
        a = s.get(Asset, f.asset_id)
        assert a is not None
        return a


def test_scan_is_incremental_and_never_touches_originals(
    library: dict[str, Path], sf: sessionmaker[Session], add_source: Callable[[Path], int]
) -> None:
    root = library["A"].parent.parent
    before = snapshot(root)
    sid = add_source(root)
    first = scan_source(sf, sid)
    assert first["new"] == len(before) and first["unchanged"] == 0
    second = scan_source(sf, sid)
    assert second["new"] == 0 and second["unchanged"] == len(before)
    assert snapshot(root) == before


def test_scan_detects_changes_and_removals(
    tmp_path: Path, sf: sessionmaker[Session], add_source: Callable[[Path], int]
) -> None:
    (tmp_path / "a.jpg").write_bytes(b"1")
    (tmp_path / "b.jpg").write_bytes(b"2")
    (tmp_path / "notes.txt").write_text("ignored")
    sid = add_source(tmp_path)
    assert scan_source(sf, sid)["new"] == 2
    (tmp_path / "a.jpg").write_bytes(b"changed!")
    (tmp_path / "b.jpg").unlink()
    st = scan_source(sf, sid)
    assert (st["changed"], st["removed"]) == (1, 1)


def test_skip_dirs_excludes_target_folder(
    tmp_path: Path, sf: sessionmaker[Session], add_source: Callable[[Path], int]
) -> None:
    (tmp_path / "out").mkdir()
    (tmp_path / "out" / "x.jpg").write_bytes(b"1")
    (tmp_path / "y.jpg").write_bytes(b"2")
    sid = add_source(tmp_path)
    assert scan_source(sf, sid, skip_dirs=[str(tmp_path / "out")])["new"] == 1


def test_metadata_dates_gps_and_dimensions(
    scanned: sessionmaker[Session], library: dict[str, Path]
) -> None:
    a = asset_of(scanned, library["A"])
    assert a.taken_at is not None and a.taken_at.isoformat() == "2024-07-12T10:15:00"
    assert a.date_source == "exif" and a.loc_source == "gps"
    assert a.lat == pytest.approx(50.0614, abs=1e-3) and a.lon == pytest.approx(19.9372, abs=1e-3)
    assert (a.width, a.height) == (1600, 1200)
    assert a.camera == "PENTAX K-1"

    b = asset_of(scanned, library["B"])
    assert b.lat is None and b.loc_source is None

    c = asset_of(scanned, library["C"])
    assert c.date_source == "filename" and c.taken_at is not None
    assert c.taken_at.isoformat() == "2023-05-01T12:00:00"
    assert asset_of(scanned, library["D"]).date_source == "mtime"


def test_video_metadata(scanned: sessionmaker[Session], library: dict[str, Path]) -> None:
    v = asset_of(scanned, library["V"])
    assert v.media_kind == "video" and v.duration and v.duration > 1


def test_bundles_raw_jpeg_and_sidecar(
    scanned: sessionmaker[Session], library: dict[str, Path]
) -> None:
    pair = asset_of(scanned, library["E_jpg"])
    assert asset_of(scanned, library["E_pef"]).id == pair.id
    with scanned() as s:
        assert s.query(File).filter(File.asset_id == pair.id).count() == 2
    a = asset_of(scanned, library["A"])
    with scanned() as s:
        kinds = sorted(f.kind for f in s.query(File).filter(File.asset_id == a.id))
    assert kinds == ["photo", "sidecar"]
    # copies in other folders are separate assets (they are duplicates, not a bundle)
    assert asset_of(scanned, library["A_small"]).id != a.id


def test_build_assets_is_idempotent(scanned: sessionmaker[Session]) -> None:
    with scanned() as s:
        n = s.query(Asset).count()
    stats = build_assets(scanned)
    assert stats["created"] == 0 and stats["orphans_removed"] == 0
    with scanned() as s:
        assert s.query(Asset).count() == n


def test_manual_location_survives_rebuild(
    scanned: sessionmaker[Session], library: dict[str, Path]
) -> None:
    b = asset_of(scanned, library["B"])
    with scanned() as s:
        row = s.get(Asset, b.id)
        assert row is not None
        row.loc_source, row.country = "manual", "Poland"
        s.commit()
    build_assets(scanned)
    again = asset_of(scanned, library["B"])
    assert again.loc_source == "manual" and again.country == "Poland"


def test_inventory_and_move_script(
    scanned: sessionmaker[Session], library: dict[str, Path], tmp_path: Path
) -> None:
    root = library["A"].parent.parent
    n = write_inventory(scanned, tmp_path / "inv.csv")
    with open(tmp_path / "inv.csv", newline="", encoding="utf-8-sig") as fh:
        rows = list(csv.DictReader(fh))
    assert n == len(rows) == len(snapshot(root))
    assert {r["path"] for r in rows} >= {str(library["A"]), str(library["V"])}
    script = write_move_script(tmp_path / "move.ps1", tmp_path / "inv.csv").read_text("utf-8-sig")
    assert "-DryRun" in script and "Move-Item" in script and str(tmp_path / "inv.csv") in script


def test_move_verified_only_moves_verified_files(
    tmp_path: Path, sf: sessionmaker[Session], add_source: Callable[[Path], int]
) -> None:
    src = tmp_path / "photos"
    src.mkdir()
    (src / "keep.jpg").write_bytes(b"1")
    (src / "move.jpg").write_bytes(b"2")
    scan_source(sf, add_source(src))
    backup = tmp_path / "backup"
    verified: Callable[[File], bool] = lambda f: f.path.endswith("move.jpg")  # noqa: E731
    plan = move_verified(sf, backup, verified, dry_run=True)
    assert len(plan) == 1 and (src / "move.jpg").exists()  # dry run changes nothing
    move_verified(sf, backup, verified, dry_run=False)
    assert not (src / "move.jpg").exists() and (src / "keep.jpg").exists()
    assert (backup / "photos" / "move.jpg").read_bytes() == b"2"


def test_thumbnails_for_jpeg_raw_and_video(library: dict[str, Path], tmp_path: Path) -> None:
    for key, kind in [("A", "photo"), ("E_pef", "raw"), ("V", "video"), ("A_png", "photo")]:
        dest = make_thumbnail(str(library[key]), kind, tmp_path / f"{key}.jpg", 128)
        from PIL import Image

        with Image.open(dest) as im:
            assert max(im.size) <= 128
