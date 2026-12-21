"""Tests for configurable 4-criterion duplicate grouping, rules, reports, and API."""

from __future__ import annotations

import asyncio
import csv
from collections.abc import Callable
from pathlib import Path

import httpx
import openpyxl
from sqlalchemy.orm import Session, sessionmaker

from photos_organizer.config import DedupSettings, DupKind, Settings
from photos_organizer.db.models import Asset, File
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


def _ids_map(sf: sessionmaker[Session]) -> dict[int, Asset]:
    with sf() as s:
        return {a.id: a for a in s.query(Asset).all()}


def test_configurable_criteria_combinations_and_crop_rejection(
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

    a_id = _asset_id(sf, library["A"])
    a_small_id = _asset_id(sf, library["A_small"])
    a_png_id = _asset_id(sf, library["A_png"])
    a_same_png_id = _asset_id(sf, library["A_png_same_res"])
    a_rec_id = _asset_id(sf, library["A_recompressed"])
    a_bw_id = _asset_id(sf, library["A_bright_bw"])
    b_id = _asset_id(sf, library["B"])
    b_exact_id = _asset_id(sf, library["B_exact"])
    b_crop_id = _asset_id(sf, library["B_crop"])
    b_flip_id = _asset_id(sf, library["B_flip"])
    v_id = _asset_id(sf, library["V"])
    v_reenc_id = _asset_id(sf, library["V_reenc"])

    # 1) Only EXACT_BINARY enabled -> only B + B_exact grouped
    c1 = build_duplicate_groups(sf, DedupSettings(enabled_criteria=[DupKind.EXACT_BINARY]))
    assert c1["exact_binary"] == 1
    assert c1["different_format"] == 0 and c1["different_resolution"] == 0
    m = _ids_map(sf)
    assert m[b_id].dup_group_id is not None
    assert m[b_id].dup_group_id == m[b_exact_id].dup_group_id
    assert m[a_id].dup_group_id is None

    # 2) EXACT_BINARY + DIFFERENT_FORMAT -> A grouped with A_png_same_res & A_recompressed, NOT A_small or A_bw
    c2 = build_duplicate_groups(
        sf, DedupSettings(enabled_criteria=[DupKind.EXACT_BINARY, DupKind.DIFFERENT_FORMAT])
    )
    assert c2["exact_binary"] == 1 and c2["different_format"] == 1
    m = _ids_map(sf)
    assert len({m[x].dup_group_id for x in (a_id, a_same_png_id, a_rec_id)}) == 1
    assert m[a_small_id].dup_group_id is None
    assert m[a_bw_id].dup_group_id is None

    # 3) + DIFFERENT_RESOLUTION -> adds A_small, A_png, and re-encoded video, still excludes A_bright_bw
    c3 = build_duplicate_groups(
        sf,
        DedupSettings(
            enabled_criteria=[
                DupKind.EXACT_BINARY,
                DupKind.DIFFERENT_FORMAT,
                DupKind.DIFFERENT_RESOLUTION,
            ]
        ),
    )
    assert c3["different_resolution"] >= 2
    m = _ids_map(sf)
    assert (
        len({m[x].dup_group_id for x in (a_id, a_small_id, a_png_id, a_same_png_id, a_rec_id)}) == 1
    )
    assert m[a_bw_id].dup_group_id is None
    assert m[v_id].dup_group_id == m[v_reenc_id].dup_group_id

    # 4) All 4 criteria enabled -> adds A_bright_bw, still REJECTS B_crop and B_flip
    build_duplicate_groups(sf, DedupSettings(enabled_criteria=list(DupKind)))
    m = _ids_map(sf)
    assert m[a_bw_id].dup_group_id == m[a_id].dup_group_id
    assert m[b_crop_id].dup_group_id is None
    assert m[b_flip_id].dup_group_id is None

    # RAW+JPEG pair is ONE asset, never a duplicate group
    e_id = _asset_id(sf, library["E_jpg"])
    assert m[e_id].dup_group_id is None

    # Suggest keeper for A group prefers A (highest resolution + GPS + richest metadata)
    with sf() as s:
        a_members = [
            (m[x], s.query(File).filter(File.asset_id == x).all())
            for x in (a_id, a_small_id, a_png_id, a_rec_id)
        ]
        assert suggest_keeper(a_members) == a_id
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


async def test_dedup_api_criteria_resolve_undo_and_reports(
    library: dict[str, Path], tmp_path: Path
) -> None:
    root = library["A"].parent.parent
    app = create_app(Settings(data_dir=tmp_path / "data"))
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        await c.post("/api/sources", json={"path": str(root)})

        # Toggle criteria via PATCH /api/settings
        upd = await c.patch(
            "/api/settings",
            json={
                "dedup_enabled_criteria": [
                    "exact_binary",
                    "different_format",
                    "different_resolution",
                    "graphical_adjusted",
                ]
            },
        )
        assert upd.status_code == 200
        assert len(upd.json()["dedup"]["enabled_criteria"]) == 4

        crit = await c.get("/api/duplicates/criteria")
        assert crit.status_code == 200 and len(crit.json()) == 4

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
        assert dups["total"] >= 3
        first = dups["items"][0]
        one = await c.get(f"/api/duplicates/{first['id']}")
        assert one.status_code == 200 and one.json()["id"] == first["id"]
        suggested = first["suggested_asset_id"]
        res = await c.post(
            f"/api/duplicates/{first['id']}/resolve",
            json={
                "kept_asset_id": suggested,
                "remember_rule": {
                    "name": "Keep highest res",
                    "applies_to": ["exact_binary", "different_format", "different_resolution"],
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

        # Multi-keep: keep two members from the same group
        if len(first["members"]) >= 2:
            two_ids = [m["id"] for m in first["members"][:2]]
            multi = await c.post(
                f"/api/duplicates/{first['id']}/resolve",
                json={"kept_asset_ids": two_ids},
            )
            assert multi.status_code == 200
            manual_list = (await c.get("/api/duplicates?status=manual")).json()["items"]
            assert sorted(manual_list[0]["kept_asset_ids"]) == sorted(two_ids)
            from photos_organizer.organize.planner import build_copy_plan

            plan = build_copy_plan(
                app.state.session_factory,  # type: ignore[attr-defined]
                Settings(data_dir=tmp_path / "data", target_dir=tmp_path / "out"),
            )
            planned_aids = {it.asset_id for it in plan.items}
            assert set(two_ids).issubset(planned_aids)

            # Skip all (0 kept) -> none of the group's members are included in the copy plan
            skip = await c.post(
                f"/api/duplicates/{first['id']}/resolve",
                json={"kept_asset_ids": []},
            )
            assert skip.status_code == 200
            plan_skipped = build_copy_plan(
                app.state.session_factory,  # type: ignore[attr-defined]
                Settings(data_dir=tmp_path / "data", target_dir=tmp_path / "out"),
            )
            skipped_planned_aids = {it.asset_id for it in plan_skipped.items}
            member_ids = {m["id"] for m in first["members"]}
            assert member_ids.isdisjoint(skipped_planned_aids)

        rules = (await c.get("/api/rules")).json()
        assert len(rules) == 1
        assert (await c.delete(f"/api/rules/{rules[0]['id']}")).status_code == 204
        assert (await c.post("/api/rules/apply")).status_code == 200

        for ext in ("csv", "xlsx", "html"):
            rep = await c.get(f"/api/reports/duplicates.{ext}")
            assert rep.status_code == 200 and len(rep.content) > 50
