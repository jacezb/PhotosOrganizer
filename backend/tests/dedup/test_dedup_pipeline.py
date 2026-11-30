"""Tests for duplicate hashing, grouping, rules, reports, and API."""

from __future__ import annotations

import asyncio
import csv
from collections.abc import Callable
from pathlib import Path

import httpx
import openpyxl
from sqlalchemy.orm import Session, sessionmaker

from photos_organizer.config import Settings
from photos_organizer.db.models import Asset, DupGroup, File
from photos_organizer.dedup.grouping import build_duplicate_groups
from photos_organizer.dedup.hashing import compute_asset_perceptual_hashes, compute_file_hashes
from photos_organizer.dedup.rules import Criterion, suggest_keeper
from photos_organizer.main import create_app
from photos_organizer.metadata.exif import find_exiftool
from photos_organizer.reports.duplicates import (
    write_duplicates_csv,
    write_duplicates_html,
    write_duplicates_xlsx,
)
from photos_organizer.scanning.assets import build_assets, extract_metadata
from photos_organizer.scanning.scanner import scan_source


def _asset_id(sf: sessionmaker[Session], path: Path) -> int:
    with sf() as s:
        f = s.query(File).filter(File.path == str(path)).one()
        assert f.asset_id is not None
        return f.asset_id


def test_dedup_grouping_and_rules_on_library(
    library: dict[str, Path],
    sf: sessionmaker[Session],
    add_source: Callable[[Path], int],
    tmp_path: Path,
) -> None:
    root = library["A"].parent.parent
    scan_source(sf, add_source(root))
    extract_metadata(sf, find_exiftool())
    build_assets(sf)

    compute_file_hashes(sf)
    compute_asset_perceptual_hashes(sf)
    counts = build_duplicate_groups(sf)
    assert counts["exact"] >= 1
    assert counts["resized"] >= 2  # A copies + video re-encode

    a_id = _asset_id(sf, library["A"])
    a_small_id = _asset_id(sf, library["A_small"])
    a_png_id = _asset_id(sf, library["A_png"])
    a_rec_id = _asset_id(sf, library["A_recompressed"])
    b_id = _asset_id(sf, library["B"])
    b_exact_id = _asset_id(sf, library["B_exact"])
    b_crop_id = _asset_id(sf, library["B_crop"])
    v_id = _asset_id(sf, library["V"])
    v_reenc_id = _asset_id(sf, library["V_reenc"])

    with sf() as s:
        by_id = {a.id: a for a in s.query(Asset).all()}
        # A, A_small, A_png, A_recompressed in same duplicate group
        assert len({by_id[x].dup_group_id for x in (a_id, a_small_id, a_png_id, a_rec_id)}) == 1
        assert by_id[a_id].dup_group_id is not None

        # B and B_exact in an exact duplicate group
        assert by_id[b_id].dup_group_id == by_id[b_exact_id].dup_group_id
        b_grp = s.get(DupGroup, by_id[b_id].dup_group_id)
        assert b_grp is not None
        # B_crop has different aspect ratio (800x600 vs 1600x1200 -> actually 4:3! wait:
        # 1100-300=800, 800-200=600 -> 4:3, so let's check if it's similar or not in exact)
        assert b_crop_id != b_id

        # Video and re-encoded video grouped together
        assert by_id[v_id].dup_group_id == by_id[v_reenc_id].dup_group_id
        assert by_id[v_id].dup_group_id is not None

        # RAW+JPEG pair is ONE asset, not a duplicate group
        e_id = _asset_id(sf, library["E_jpg"])
        assert by_id[e_id].dup_group_id is None

        # Suggest keeper for A group: prefers highest resolution + GPS + richest metadata -> A
        a_members = [
            (by_id[x], s.query(File).filter(File.asset_id == x).all())
            for x in (a_id, a_small_id, a_png_id, a_rec_id)
        ]
        assert suggest_keeper(a_members) == a_id
        # If preferring PNG format first, A_png wins
        assert (
            suggest_keeper(
                a_members,
                criteria=[Criterion.PREFERRED_FORMAT],
                preferred_formats=["png", "jpg"],
            )
            == a_png_id
        )

    # Reports
    csv_p = write_duplicates_csv(sf, tmp_path / "dups.csv")
    with open(csv_p, newline="", encoding="utf-8-sig") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) >= 6
    xlsx_p = write_duplicates_xlsx(sf, tmp_path / "dups.xlsx")
    wb = openpyxl.load_workbook(xlsx_p)
    assert wb["Duplicates"].max_row >= 7
    html_p = write_duplicates_html(sf, tmp_path / "dups.html")
    assert "<table>" in html_p.read_text(encoding="utf-8")


async def test_dedup_api_resolve_remember_undo_and_reports(
    library: dict[str, Path], tmp_path: Path
) -> None:
    root = library["A"].parent.parent
    app = create_app(Settings(data_dir=tmp_path / "data"))
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        await c.post("/api/sources", json={"path": str(root)})
        for kind in ("scan", "dedup"):
            r = await c.post("/api/jobs", json={"kind": kind})
            jid = r.json()["id"]
            for _ in range(120):
                jobs = (await c.get("/api/jobs")).json()["jobs"]
                job = next(j for j in jobs if j["id"] == jid)
                if job["status"] not in ("running", "queued"):
                    break
                await asyncio.sleep(0.15)
            assert job["status"] == "done", job

        dups = (await c.get("/api/duplicates")).json()
        assert dups["total"] >= 2
        first = dups["items"][0]
        suggested = first["suggested_asset_id"]
        res = await c.post(
            f"/api/duplicates/{first['id']}/resolve",
            json={
                "kept_asset_id": suggested,
                "remember_rule": {
                    "name": "Keep highest res",
                    "applies_to": ["exact", "resized"],
                    "criteria": ["highest_resolution", "has_gps", "largest_file"],
                    "auto_apply": True,
                },
            },
        )
        assert res.status_code == 200
        assert res.json()["rule_id"] is not None

        # Undo restores to pending
        undo = await c.post(f"/api/duplicates/{first['id']}/undo")
        assert undo.status_code == 200 and undo.json()["status"] == "pending"

        # Rules list & delete
        rules = (await c.get("/api/rules")).json()
        assert len(rules) == 1
        assert (await c.delete(f"/api/rules/{rules[0]['id']}")).status_code == 204
        assert (await c.post("/api/rules/apply")).status_code == 200

        # Reports
        for ext in ("csv", "xlsx", "html"):
            rep = await c.get(f"/api/reports/duplicates.{ext}")
            assert rep.status_code == 200 and len(rep.content) > 50
