"""Tests for description builder, embeddings, hybrid RRF search, filters, and API."""

from __future__ import annotations

import asyncio
from datetime import datetime
from pathlib import Path

import httpx

from photos_organizer.config import Settings
from photos_organizer.db.models import Asset, Description
from photos_organizer.db.session import init_db, make_engine, make_session_factory
from photos_organizer.main import create_app
from photos_organizer.search.descriptions import ensure_descriptions
from photos_organizer.search.embedder import HashingEmbedder
from photos_organizer.search.index import hybrid_search, index_descriptions


def test_hybrid_search_ranks_and_filters(tmp_path: Path) -> None:
    engine = make_engine(tmp_path / "s.db")
    init_db(engine)
    sf = make_session_factory(engine)
    with sf() as s:
        a1 = Asset(
            taken_at=datetime(2024, 7, 12, 10, 0),
            country="Poland",
            city="Krakow",
            place="Wawel Castle",
            media_kind="photo",
        )
        a2 = Asset(
            taken_at=datetime(2023, 8, 1, 9, 0),
            country="Italy",
            city="Rome",
            place="Colosseum",
            media_kind="photo",
        )
        a3 = Asset(
            taken_at=datetime(2024, 7, 12, 12, 0),
            country="Poland",
            city="Zakopane",
            media_kind="video",
        )
        s.add_all([a1, a2, a3])
        s.flush()
        s.add(
            Description(
                asset_id=a3.id,
                text="Snowy mountain valley in Zakopane, Tatra Mountains",
                origin="llm",
            )
        )
        s.commit()

    ensure_descriptions(sf)
    emb = HashingEmbedder()
    assert index_descriptions(engine, sf, emb) == 3

    hits = hybrid_search(engine, sf, emb, "Krakow castle")
    assert hits and hits[0]["city"] == "Krakow"

    filtered = hybrid_search(engine, sf, emb, "mountain", media_kind="video", country="Poland")
    assert len(filtered) == 1 and filtered[0]["city"] == "Zakopane"


async def test_search_api_end_to_end(library: dict[str, Path], tmp_path: Path) -> None:
    root = library["A"].parent.parent
    app = create_app(Settings(data_dir=tmp_path / "data"))
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        await c.post("/api/sources", json={"path": str(root)})
        for kind in ("scan", "events", "index"):
            r = await c.post("/api/jobs", json={"kind": kind})
            jid = r.json()["id"]
            for _ in range(120):
                jobs = (await c.get("/api/jobs")).json()["jobs"]
                job = next(j for j in jobs if j["id"] == jid)
                if job["status"] not in ("running", "queued"):
                    break
                await asyncio.sleep(0.15)
            assert job["status"] == "done", job

        res = (await c.get("/api/search?q=Krakow")).json()
        assert res["total"] >= 1
        assert res["items"][0]["country"] == "Poland"
