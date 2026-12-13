"""Tests for folder template, Windows sanitization, copy planner, executor, and API."""

from __future__ import annotations

import asyncio
import csv
import hashlib
from datetime import datetime
from pathlib import Path

import httpx

from photos_organizer.config import DEFAULT_TEMPLATE, Settings
from photos_organizer.db.models import Asset, EventGroup
from photos_organizer.main import create_app
from photos_organizer.organize.executor import execute_copy_plan
from photos_organizer.organize.planner import build_copy_plan
from photos_organizer.organize.sanitize import resolve_collision, sanitize_segment
from photos_organizer.organize.template import (
    asset_tokens,
    effective_template,
    render_filename,
    render_template,
    resolve_format,
    template_ends_with_format,
)


def _snapshot(root: Path) -> dict[str, str]:
    return {
        str(p): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


def test_template_rendering_and_format_last_level() -> None:
    a = Asset(
        taken_at=datetime(2024, 7, 12, 10, 15),
        country="Poland",
        region="Lesser Poland",
        city="Krakow",
        place="Wawel Castle",
    )
    assert resolve_format("jpeg") == "JPG"
    assert resolve_format("PEF") == "PEF"
    assert not template_ends_with_format(DEFAULT_TEMPLATE)
    assert template_ends_with_format(f"{DEFAULT_TEMPLATE}/{{format}}")

    segs_pef = render_template(DEFAULT_TEMPLATE, asset_tokens(a, "pef"))
    assert segs_pef == ["Krakow"]

    segs_jpg = render_template(DEFAULT_TEMPLATE, asset_tokens(a, "jpeg"))
    assert segs_jpg == ["Krakow"]

    # Fallback when no event, location, or date
    empty = Asset()
    segs_empty = render_template(DEFAULT_TEMPLATE, asset_tokens(empty, "heif"))
    assert segs_empty == ["Other"]

    # Event group places all formats into one folder named after the event
    ev_named = EventGroup(id=7, name="Trip to Rome")
    assert render_template(DEFAULT_TEMPLATE, asset_tokens(a, "pef", event=ev_named)) == [
        "Trip to Rome"
    ]
    assert render_template(DEFAULT_TEMPLATE, asset_tokens(a, "jpeg", event=ev_named)) == [
        "Trip to Rome"
    ]

    # Source path context token: appended when enabled, omitted when None
    tpl_ctx = effective_template(
        DEFAULT_TEMPLATE, use_source_path_context=True, position="before_format"
    )
    assert render_template(tpl_ctx, asset_tokens(a, "pef", source_context="Anna Wedding")) == [
        "Krakow",
        "Anna Wedding",
    ]
    assert render_template(tpl_ctx, asset_tokens(a, "pef", source_context=None)) == segs_pef

    # Event start date keeps multi-month trip in one month folder & chronological filename keeps shot time
    ev = EventGroup(name="BergamoComo2018", start=datetime(2018, 7, 29, 9, 0))
    aug_photo = Asset(
        taken_at=datetime(2018, 8, 2, 14, 5, 9),
        country="Italy",
        city="Como",
    )
    toks_trip = asset_tokens(
        aug_photo,
        "jpg",
        event=ev,
        orig_stem="IMGP1234",
        use_event_start_date=True,
    )
    assert render_template("{year}/{month:02}/{country}/{event_name|city}/{format}", toks_trip) == [
        "2018",
        "07",
        "Italy",
        "BergamoComo2018",
        "JPG",
    ]
    assert (
        render_filename(
            "{date_compact}_{time_compact}_{country}_{city|event_name|place}_{orig_stem}",
            toks_trip,
            ".JPG",
        )
        == "20180802_140509_Italy_Como_IMGP1234.JPG"
    )
    # {place} resolves from asset.place when city/event_name are absent
    place_only = Asset(
        taken_at=datetime(2024, 5, 1, 9, 0, 0), country="Poland", place="Wawel Castle"
    )
    toks_place = asset_tokens(place_only, "jpg", orig_stem="IMG_1")
    assert toks_place["place"] == "Wawel Castle"
    assert (
        render_filename("{date_compact}_{country}_{city|event_name|place}_{orig_stem}", toks_place, ".jpg")
        == "20240501_Poland_Wawel_Castle_IMG_1.jpg"
    )


def test_windows_sanitization_and_collisions(tmp_path: Path) -> None:
    assert sanitize_segment("CON") == "_CON"
    assert sanitize_segment("a<b>c:d/e\\f|g?h*i. ") == "a_b_c_d_e_f_g_h_i"
    used: set[str] = set()
    p1 = resolve_collision(tmp_path / "IMG.JPG", used)
    p2 = resolve_collision(tmp_path / "img.jpg", used)  # case-insensitive collision
    assert p1.name == "IMG.JPG"
    assert p2.name == "img_2.jpg"


async def test_organize_end_to_end_no_duplicates_and_originals_untouched(
    library: dict[str, Path], tmp_path: Path
) -> None:
    src_root = library["A"].parent.parent
    before_hashes = _snapshot(src_root)
    target_dir = tmp_path / "organized"

    app = create_app(Settings(data_dir=tmp_path / "data", target_dir=target_dir))
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        await c.post("/api/sources", json={"path": str(src_root)})
        for kind in ("scan", "dedup", "events"):
            r = await c.post("/api/jobs", json={"kind": kind})
            jid = r.json()["id"]
            for _ in range(120):
                jobs = (await c.get("/api/jobs")).json()["jobs"]
                job = next(j for j in jobs if j["id"] == jid)
                if job["status"] not in ("running", "queued"):
                    break
                await asyncio.sleep(0.15)
            assert job["status"] == "done", job

        # Auto-resolve all duplicate groups via a rule
        await c.post(
            "/api/rules",
            json={
                "name": "Keep best",
                "applies_to": [
                    "exact_binary",
                    "different_format",
                    "different_resolution",
                    "graphical_adjusted",
                ],
                "criteria": ["highest_resolution", "has_gps", "largest_file"],
                "auto_apply": True,
            },
        )
        await c.post("/api/rules/apply")

        prev = (await c.post("/api/organize/preview", json={})).json()
        assert prev["excluded_duplicates"] >= 3
        assert prev["enough_space"] is True

        exec_r = await c.post("/api/organize/execute")
        assert exec_r.status_code == 202
        jid = exec_r.json()["id"]
        for _ in range(120):
            jobs = (await c.get("/api/jobs")).json()["jobs"]
            job = next(j for j in jobs if j["id"] == jid)
            if job["status"] not in ("running", "queued"):
                break
            await asyncio.sleep(0.15)
        assert job["status"] == "done", job

    # Verify manifest and folder structure
    manifest = target_dir / "manifest.csv"
    assert manifest.exists()
    with open(manifest, newline="", encoding="utf-8-sig") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == prev["file_count"]

    # RAW+JPEG pair share the same event group folder (all formats in one directory)
    pef_files = list(target_dir.rglob("*.PEF"))
    jpg_files = list(target_dir.rglob("IMGP0001.JPG"))
    assert len(pef_files) == 1 and len(jpg_files) == 1
    assert pef_files[0].parent == jpg_files[0].parent

    # Resume / idempotency: second execution skips already verified files
    plan = build_copy_plan(app.state.session_factory, app.state.settings)  # type: ignore[attr-defined]
    res2 = execute_copy_plan(plan)
    assert res2["copied"] == 0 and res2["skipped_verified"] == len(plan.items)

    # Renaming an event group moves its planned output to the new group folder name
    with app.state.session_factory() as s:  # type: ignore[attr-defined]
        grp = s.query(EventGroup).first()
        assert grp is not None and grp.name
        gid = grp.id
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        rn = await c.patch(f"/api/events/{gid}/name", json={"name": "Custom Trip Folder"})
        assert rn.status_code == 200 and rn.json()["name"] == "Custom Trip Folder"
    plan_renamed = build_copy_plan(app.state.session_factory, app.state.settings)  # type: ignore[attr-defined]
    assert any(
        Path(it.target_path).parent == target_dir / "Custom Trip Folder"
        for it in plan_renamed.items
    )

    # Hard rule: originals are completely untouched
    assert _snapshot(src_root) == before_hashes
