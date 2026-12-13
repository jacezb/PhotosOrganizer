"""Tests for vision LLM providers, representative selection, caching, budget, and API."""

from __future__ import annotations

import asyncio
import io
import json
from collections.abc import Callable
from pathlib import Path

import httpx
from PIL import Image
from sqlalchemy.orm import Session, sessionmaker

from photos_organizer.config import LlmSettings, Settings
from photos_organizer.db.models import Description, EventGroup
from photos_organizer.events.grouping import build_event_groups
from photos_organizer.events.propagation import geocode_gps_assets, propagate_group_locations
from photos_organizer.llm.analyzer import (
    analyze_group,
    analyze_pending_groups,
    estimate_llm_cost,
    prepare_llm_jpeg,
)
from photos_organizer.llm.base import LocationGuess, MockVisionProvider
from photos_organizer.llm.providers import GeminiProvider, OllamaProvider, OpenAIProvider
from photos_organizer.main import create_app
from photos_organizer.metadata.exif import find_exiftool
from photos_organizer.scanning.assets import build_assets, extract_metadata
from photos_organizer.scanning.scanner import scan_source


def _sample_guess_json() -> str:
    return LocationGuess(
        country="Italy",
        region="Lazio",
        city="Rome",
        landmark="Colosseum",
        scene_description="Ancient Roman amphitheatre under blue sky.",
        tags=["colosseum", "rome", "architecture"],
        confidence=0.92,
        reasoning="Distinctive travertine arches.",
    ).model_dump_json()


async def test_providers_with_mock_transport() -> None:
    payload = _sample_guess_json()

    gem = GeminiProvider(
        "k",
        transport=httpx.MockTransport(
            lambda r: httpx.Response(
                200, json={"candidates": [{"content": {"parts": [{"text": payload}]}}]}
            )
        ),
    )
    g1 = await gem.describe_location([b"img"], {"date": "2024-07-01"})
    assert g1.city == "Rome" and g1.landmark == "Colosseum"

    oai = OpenAIProvider(
        "k",
        transport=httpx.MockTransport(
            lambda r: httpx.Response(200, json={"choices": [{"message": {"content": payload}}]})
        ),
    )
    g2 = await oai.describe_location([b"img"], {})
    assert g2.country == "Italy"

    oll = OllamaProvider(
        "qwen2.5vl",
        transport=httpx.MockTransport(
            lambda r: httpx.Response(200, json={"message": {"content": json.loads(payload)}})
        ),
    )
    g3 = await oll.describe_location([b"img"], {})
    assert g3.landmark == "Colosseum"


def test_prepare_llm_jpeg_strips_exif_and_downscales(library: dict[str, Path]) -> None:
    data = prepare_llm_jpeg(str(library["A"]), "photo", max_px=512)
    im = Image.open(io.BytesIO(data))
    assert max(im.size) <= 512
    assert im.getexif().get(34853) is None  # GPS IFD stripped


def test_selective_llm_caching_budget_and_low_confidence(
    library: dict[str, Path],
    sf: sessionmaker[Session],
    add_source: Callable[[Path], int],
) -> None:
    root = library["A"].parent.parent
    scan_source(sf, add_source(root))
    extract_metadata(sf, find_exiftool())
    build_assets(sf)
    geocode_gps_assets(sf)
    build_event_groups(sf)
    propagate_group_locations(sf)

    settings = Settings(
        llm=LlmSettings(provider="mock", max_requests_per_run=10, min_confidence=0.6)
    )
    est = estimate_llm_cost(sf, settings)
    pending = int(est["pending_groups"])
    assert pending >= 2

    # Budget limit = 1 stops after 1 request
    limited = Settings(llm=LlmSettings(provider="mock", max_requests_per_run=1))
    prov = MockVisionProvider()
    s1 = analyze_pending_groups(sf, prov, limited)
    assert s1["requests"] == 1 and s1["stopped_at_budget"] == 1
    assert prov.calls == 1

    # Finish remaining with low-confidence provider -> flagged as "review"
    low = MockVisionProvider(
        LocationGuess(
            country=None,
            region=None,
            city=None,
            scene_description="Dark indoor room.",
            confidence=0.2,
        )
    )
    s2 = analyze_pending_groups(sf, low, settings)
    assert s2["done"] >= 1
    with sf() as s:
        assert s.query(EventGroup).filter(EventGroup.status == "review").count() >= 1
        assert s.query(Description).count() >= 2
        # Reset one group to llm_pending and re-run with same image -> hits cache (0 new calls)
        g = s.query(EventGroup).filter(EventGroup.status == "llm_done").first()
        assert g is not None
        g.status = "llm_pending"
        gid = g.id
        s.commit()

    calls_before = prov.calls
    _, used_cache = asyncio.run(analyze_group(sf, gid, prov, settings))
    assert used_cache is True and prov.calls == calls_before


async def test_llm_api_estimate_reask_and_settings(
    library: dict[str, Path], tmp_path: Path
) -> None:
    root = library["A"].parent.parent
    app = create_app(
        Settings(
            data_dir=tmp_path / "data",
            llm=LlmSettings(provider="mock"),
        )
    )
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
            assert job["status"] == "done"

        est = (await c.get("/api/llm/estimate")).json()
        assert est["pending_groups"] >= 2

        r = await c.post("/api/jobs", json={"kind": "llm"})
        jid = r.json()["id"]
        for _ in range(120):
            jobs = (await c.get("/api/jobs")).json()["jobs"]
            job = next(j for j in jobs if j["id"] == jid)
            if job["status"] not in ("running", "queued"):
                break
            await asyncio.sleep(0.15)
        assert job["status"] == "done", job

        ev = (await c.get("/api/events?status=llm_done")).json()
        assert ev["total"] >= 1
        reask = await c.post(f"/api/events/{ev['items'][0]['id']}/reask?num_reps=2")
        assert reask.status_code == 200 and reask.json()["used_cache"] is False

        st = (await c.get("/api/settings")).json()
        assert st["llm"]["provider"] == "mock"

        # Concurrent reask calls on multiple event groups must both succeed without interrupting each other
        all_events = (await c.get("/api/events")).json()["items"]
        assert len(all_events) >= 2
        r1, r2 = await asyncio.gather(
            c.post(f"/api/events/{all_events[0]['id']}/reask?num_reps=1"),
            c.post(f"/api/events/{all_events[1]['id']}/reask?num_reps=1"),
        )
        assert r1.status_code == 200 and r2.status_code == 200
