from __future__ import annotations

import csv
import threading
from datetime import datetime
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import text

from photos_organizer.config import Settings, save_persisted_settings
from photos_organizer.db.models import (
    Asset,
    Description,
    DupGroup,
    DupRule,
    EventGroup,
    File,
    GeocodeCache,
    Job,
    LlmResult,
    PathLabelCache,
    SourceFolder,
)
from photos_organizer.main import create_app
from photos_organizer.search.embedder import pack_vector


def _seed_full_state(tmp_path: Path) -> tuple[TestClient, Path, Path, Path]:
    data_dir = tmp_path / "data"
    src_dir = tmp_path / "source"
    target_dir = tmp_path / "target"
    src_dir.mkdir(parents=True)
    target_dir.mkdir(parents=True)

    orig_file = src_dir / "IMG_0001.jpg"
    orig_file.write_bytes(b"original-photo-bytes")

    settings = Settings(data_dir=data_dir, target_dir=target_dir)
    save_persisted_settings(settings)
    app = create_app(settings)
    sf = app.state.session_factory
    engine = app.state.engine

    with sf() as s:
        src = SourceFolder(path=str(src_dir), last_scan_at=datetime(2025, 1, 1))
        s.add(src)
        s.flush()

        rule = DupRule(
            name="Prefer JPG",
            applies_to='["exact_binary"]',
            criteria='["highest_resolution"]',
            auto_apply=True,
        )
        s.add(rule)
        s.flush()

        dg = DupGroup(kind="exact_binary", status="manual", rule_id=rule.id)
        s.add(dg)
        s.flush()

        eg_gps = EventGroup(
            name="Krakow",
            start=datetime(2025, 1, 1),
            end=datetime(2025, 1, 1),
            location_json='{"country":"Poland","city":"Krakow"}',
            status="gps",
        )
        eg_llm = EventGroup(
            name="Mountains",
            start=datetime(2025, 1, 2),
            end=datetime(2025, 1, 2),
            location_json='{"country":"Poland","city":"Zakopane"}',
            status="llm_done",
        )
        s.add_all([eg_gps, eg_llm])
        s.flush()

        a_gps = Asset(
            taken_at=datetime(2025, 1, 1),
            lat=50.06,
            lon=19.94,
            loc_source="gps",
            country="Poland",
            city="Krakow",
            phash=b"\x01" * 8,
            dhash=b"\x02" * 8,
            dup_group_id=dg.id,
            event_group_id=eg_gps.id,
        )
        a_llm = Asset(
            taken_at=datetime(2025, 1, 2),
            loc_source="llm",
            country="Poland",
            city="Zakopane",
            phash=b"\x03" * 8,
            dhash=b"\x04" * 8,
            event_group_id=eg_llm.id,
        )
        s.add_all([a_gps, a_llm])
        s.flush()

        s.add_all(
            [
                File(
                    path=str(orig_file),
                    size=20,
                    mtime=1.0,
                    sha256="abc123",
                    kind="photo",
                    source_id=src.id,
                    asset_id=a_gps.id,
                ),
                LlmResult(
                    event_group_id=eg_llm.id,
                    provider="mock",
                    model="mock",
                    json='{"country":"Poland"}',
                    confidence=0.9,
                    image_sha256="deadbeef",
                ),
                Description(asset_id=a_gps.id, text="Krakow main square", origin="geocode"),
                Description(asset_id=a_llm.id, text="Snowy Tatra mountains", origin="llm"),
                GeocodeCache(grid_key="50.06,19.94", json='{"city":"Krakow"}'),
                PathLabelCache(rel_dir="Trip2025", label="Trip 2025", origin="llm"),
                Job(kind="scan", status="done", done=1, total=1),
            ]
        )
        s.commit()

        a_gps_id = a_gps.id
        a_llm_id = a_llm.id

    with engine.begin() as conn:
        for aid, txt in [(a_gps_id, "Krakow main square"), (a_llm_id, "Snowy Tatra mountains")]:
            conn.execute(
                text("INSERT INTO vec_descriptions(asset_id, embedding) VALUES (:id, :v)"),
                {"id": aid, "v": pack_vector([0.0] * 1024)},
            )
            conn.execute(
                text("INSERT INTO fts_descriptions(rowid, text) VALUES (:id, :t)"),
                {"id": aid, "t": txt},
            )

    (data_dir / "thumbs").mkdir(parents=True, exist_ok=True)
    (data_dir / "thumbs" / "1.jpg").write_bytes(b"thumb")
    (data_dir / "reports").mkdir(parents=True, exist_ok=True)
    (data_dir / "reports" / "originals_inventory.csv").write_text("x\n", encoding="utf-8")

    # Seed a copied file + manifest.csv + an unrelated file in target_dir
    copied = target_dir / "2025" / "Krakow" / "IMG_0001.jpg"
    copied.parent.mkdir(parents=True, exist_ok=True)
    copied.write_bytes(b"original-photo-bytes")
    unrelated = target_dir / "keep_me.txt"
    unrelated.write_text("do not delete", encoding="utf-8")
    with open(target_dir / "manifest.csv", "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["asset_id", "kind", "source_path", "target_path", "sha256", "status"])
        w.writerow([a_gps_id, "photo", str(orig_file), str(copied), "abc123", "copied"])

    return TestClient(app), orig_file, copied, unrelated


def test_reset_dedup_preserves_hashes_and_rules_by_default(tmp_path: Path) -> None:
    client, orig, _, _ = _seed_full_state(tmp_path)
    sf = client.app.state.session_factory  # type: ignore[union-attr]

    res = client.post("/api/reset/dedup", json={})
    assert res.status_code == 200
    assert res.json()["dup_groups_cleared"] == 1
    with sf() as s:
        assert s.query(DupGroup).count() == 0
        assert s.query(DupRule).count() == 1
        assert s.query(File).first().sha256 == "abc123"
        assert s.query(Asset).filter(Asset.dup_group_id.isnot(None)).count() == 0
    assert orig.is_file()

    # Now with clear_hashes & include_rules
    res2 = client.post("/api/reset/dedup", json={"clear_hashes": True, "include_rules": True})
    assert res2.status_code == 200
    with sf() as s:
        assert s.query(DupRule).count() == 0
        assert s.query(File).first().sha256 is None
        assert s.query(Asset).filter(Asset.phash.isnot(None)).count() == 0


def test_reset_llm_only_clears_llm_results_and_preserves_gps(tmp_path: Path) -> None:
    client, _, _, _ = _seed_full_state(tmp_path)
    sf = client.app.state.session_factory  # type: ignore[union-attr]

    res = client.post("/api/reset/llm", json={})
    assert res.status_code == 200
    assert res.json()["llm_results_cleared"] == 1
    assert res.json()["event_groups_reset"] == 1
    with sf() as s:
        assert s.query(LlmResult).count() == 0
        gps_group = s.query(EventGroup).filter_by(name="Krakow").one()
        llm_group = s.query(EventGroup).filter_by(name="Mountains").one()
        assert gps_group.status == "gps"
        assert llm_group.status == "llm_pending"
        assert llm_group.location_json is None
        # GPS asset kept its city; LLM asset cleared
        assert s.query(Asset).filter_by(city="Krakow").count() == 1
        assert s.query(Asset).filter_by(city="Zakopane").count() == 0
        # Geocode description kept; LLM description cleared
        assert s.query(Description).filter_by(origin="geocode").count() == 1
        assert s.query(Description).filter_by(origin="llm").count() == 0


def test_reset_events_preserves_raw_gps_coords(tmp_path: Path) -> None:
    client, _, _, _ = _seed_full_state(tmp_path)
    sf = client.app.state.session_factory  # type: ignore[union-attr]

    res = client.post("/api/reset/events", json={})
    assert res.status_code == 200
    with sf() as s:
        assert s.query(EventGroup).count() == 0
        assert s.query(Asset).filter(Asset.event_group_id.isnot(None)).count() == 0
        assert s.query(Asset).filter(Asset.country.isnot(None)).count() == 0
        assert s.query(Asset).filter(Asset.lat.isnot(None)).count() == 1
        # Caches preserved by default
        assert s.query(GeocodeCache).count() == 1
        assert s.query(LlmResult).count() == 1


def test_reset_index_and_path_labels(tmp_path: Path) -> None:
    client, _, _, _ = _seed_full_state(tmp_path)
    sf = client.app.state.session_factory  # type: ignore[union-attr]
    engine = client.app.state.engine  # type: ignore[union-attr]

    assert client.post("/api/reset/index", json={}).status_code == 200
    with sf() as s:
        assert s.query(Description).count() == 0
    with engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM vec_descriptions")).scalar() == 0
        assert conn.execute(text("SELECT count(*) FROM fts_descriptions")).scalar() == 0

    assert client.post("/api/reset/path_labels", json={}).status_code == 200
    with sf() as s:
        assert s.query(PathLabelCache).count() == 0


def test_reset_organize_manifest_safety(tmp_path: Path) -> None:
    client, orig, copied, unrelated = _seed_full_state(tmp_path)

    # Default does not touch target files
    res = client.post("/api/reset/organize", json={})
    assert res.status_code == 200
    assert res.json()["deleted_target_files"] == 0
    assert copied.is_file()
    assert orig.is_file()

    # Opt-in deletes only manifest-tracked copy; keeps unrelated file and original
    res2 = client.post("/api/reset/organize", json={"delete_target_files": True})
    assert res2.status_code == 200
    assert res2.json()["deleted_target_files"] == 1
    assert not copied.exists()
    assert unrelated.is_file()
    assert orig.is_file()


def test_reset_scan_keeps_sources_and_originals(tmp_path: Path) -> None:
    client, orig, _, _ = _seed_full_state(tmp_path)
    sf = client.app.state.session_factory  # type: ignore[union-attr]

    res = client.post("/api/reset/scan", json={})
    assert res.status_code == 200
    with sf() as s:
        assert s.query(SourceFolder).count() == 1
        assert s.query(SourceFolder).first().last_scan_at is None
        assert s.query(File).count() == 0
        assert s.query(Asset).count() == 0
        assert s.query(DupGroup).count() == 0
        assert s.query(EventGroup).count() == 0
        assert s.query(DupRule).count() == 1
    assert orig.is_file()


def test_reset_all_clears_everything_and_keeps_originals(tmp_path: Path) -> None:
    client, orig, copied, unrelated = _seed_full_state(tmp_path)
    sf = client.app.state.session_factory  # type: ignore[union-attr]

    res = client.post(
        "/api/reset/all",
        json={
            "include_sources": True,
            "include_rules": True,
            "reset_settings": True,
            "delete_target_files": True,
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["settings_reset"] is True
    assert body["deleted_target_files"] == 1

    with sf() as s:
        assert s.query(SourceFolder).count() == 0
        assert s.query(File).count() == 0
        assert s.query(Asset).count() == 0
        assert s.query(DupGroup).count() == 0
        assert s.query(DupRule).count() == 0
        assert s.query(EventGroup).count() == 0
        assert s.query(LlmResult).count() == 0
        assert s.query(Description).count() == 0
        assert s.query(GeocodeCache).count() == 0
        assert s.query(PathLabelCache).count() == 0
        assert s.query(Job).count() == 0

    assert not copied.exists()
    assert unrelated.is_file()
    assert orig.is_file()  # Hard rule #1: originals NEVER touched


def test_reset_rejected_when_job_active_and_404_unknown_step(tmp_path: Path) -> None:
    client, _, _, _ = _seed_full_state(tmp_path)
    runner = client.app.state.runner  # type: ignore[union-attr]

    assert client.post("/api/reset/bogus").status_code == 404

    gate = threading.Event()
    started = threading.Event()

    def hold(_ctx: object) -> None:
        started.set()
        gate.wait(2)

    runner.register("hold", hold)
    jid = runner.submit("hold")
    started.wait(2)
    try:
        res = client.post("/api/reset/scan", json={})
        assert res.status_code == 409
    finally:
        gate.set()
        runner.wait(jid)
