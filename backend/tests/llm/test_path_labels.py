"""Tests for LLM source-path extraction, batching, caching, manual overrides, and API."""

from __future__ import annotations

import asyncio
from pathlib import Path

import httpx
from sqlalchemy.orm import Session, sessionmaker

from photos_organizer.config import LlmSettings, Settings
from photos_organizer.db.models import File, PathLabelCache, SourceFolder
from photos_organizer.llm.base import MockVisionProvider, PathLabelBatch, PathLabelItem
from photos_organizer.llm.path_labels import extract_missing_path_labels, get_path_labels_map
from photos_organizer.llm.providers import (
    GeminiProvider,
    OllamaProvider,
    OpenAIProvider,
    _gemini_schema,
)
from photos_organizer.main import create_app


def test_gemini_schema_inlines_refs_and_removes_unsupported_keys() -> None:
    from photos_organizer.llm.base import LocationGuess

    for model in (PathLabelBatch, LocationGuess):
        raw = _gemini_schema(model.model_json_schema())
        dumped = str(raw)
        assert "$defs" not in dumped
        assert "$ref" not in dumped
        assert "anyOf" not in dumped


async def test_providers_extract_path_labels_mock_transport() -> None:
    payload = PathLabelBatch(
        items=[
            PathLabelItem(rel_dir="2024_Summer/Wakacje_Bieszczady", label="Bieszczady Summer"),
            PathLabelItem(rel_dir="DCIM/100PENTX", label=None),
        ]
    ).model_dump_json()

    gem = GeminiProvider(
        "k",
        transport=httpx.MockTransport(
            lambda r: httpx.Response(
                200, json={"candidates": [{"content": {"parts": [{"text": payload}]}}]}
            )
        ),
    )
    res_g = await gem.extract_path_labels(["2024_Summer/Wakacje_Bieszczady", "DCIM/100PENTX"])
    assert res_g["2024_Summer/Wakacje_Bieszczady"] == "Bieszczady Summer"
    assert res_g["DCIM/100PENTX"] is None

    oai = OpenAIProvider(
        "k",
        transport=httpx.MockTransport(
            lambda r: httpx.Response(200, json={"choices": [{"message": {"content": payload}}]})
        ),
    )
    res_o = await oai.extract_path_labels(["2024_Summer/Wakacje_Bieszczady", "DCIM/100PENTX"])
    assert res_o == res_g

    oll = OllamaProvider(
        "qwen2.5vl",
        transport=httpx.MockTransport(
            lambda r: httpx.Response(200, json={"message": {"content": payload}})
        ),
    )
    res_l = await oll.extract_path_labels(["2024_Summer/Wakacje_Bieszczady", "DCIM/100PENTX"])
    assert res_l == res_g


def test_extract_missing_path_labels_caches_and_preserves_manual(
    sf: sessionmaker[Session], tmp_path: Path
) -> None:
    src_root = tmp_path / "photos"
    with sf() as s:
        src = SourceFolder(path=str(src_root))
        s.add(src)
        s.flush()
        s.add_all(
            [
                File(
                    path=str(src_root / "2024_Summer" / "Bieszczady_Trip" / "a.jpg"),
                    size=1,
                    mtime=0.0,
                    kind="photo",
                    source_id=src.id,
                ),
                File(
                    path=str(src_root / "DCIM" / "100PENTX" / "b.jpg"),
                    size=1,
                    mtime=0.0,
                    kind="photo",
                    source_id=src.id,
                ),
                File(
                    path=str(src_root / "Manual_Dir" / "c.jpg"),
                    size=1,
                    mtime=0.0,
                    kind="photo",
                    source_id=src.id,
                ),
            ]
        )
        s.add(PathLabelCache(rel_dir="Manual_Dir", label="My Custom Event", origin="manual"))
        s.commit()

    prov = MockVisionProvider()
    s1 = extract_missing_path_labels(sf, prov, batch_size=1)
    assert s1["extracted"] == 2 and s1["requests"] == 2
    assert prov.calls == 2

    labels = get_path_labels_map(sf)
    assert labels["Manual_Dir"] == "My Custom Event"
    assert labels["DCIM/100PENTX"] is None
    assert labels["2024_Summer/Bieszczady_Trip"] is not None

    # Second run costs 0 requests
    s2 = extract_missing_path_labels(sf, prov)
    assert s2["extracted"] == 0 and s2["requests"] == 0
    assert prov.calls == 2


async def test_path_labels_api_job_and_organize_preview(
    library: dict[str, Path], tmp_path: Path
) -> None:
    root = library["A"].parent.parent
    target_dir = tmp_path / "organized"
    app = create_app(
        Settings(
            data_dir=tmp_path / "data",
            target_dir=target_dir,
            use_source_path_context=True,
            llm=LlmSettings(provider="mock"),
        )
    )
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        await c.post("/api/sources", json={"path": str(root)})
        for kind in ("scan", "path_labels"):
            r = await c.post("/api/jobs", json={"kind": kind})
            jid = r.json()["id"]
            for _ in range(120):
                jobs = (await c.get("/api/jobs")).json()["jobs"]
                job = next(j for j in jobs if j["id"] == jid)
                if job["status"] not in ("running", "queued"):
                    break
                await asyncio.sleep(0.15)
            assert job["status"] == "done", job

        rows = (await c.get("/api/path-labels")).json()
        assert any(r["rel_dir"] == "trip" for r in rows)

        # Manual override for "trip"
        upd = await c.patch("/api/path-labels", json={"rel_dir": "trip", "label": "Krakow Weekend"})
        assert upd.status_code == 200 and upd.json()["origin"] == "manual"

        # Without {source_context} in folder_template, no hidden folder is injected
        prev_hidden = (
            await c.post("/api/organize/preview", json={"use_source_path_context": True})
        ).json()
        assert not any("Krakow Weekend" in f["folder"] for f in prev_hidden["folders"])

        # With explicit {source_context} in folder_template, it is rendered at that exact level
        prev = (
            await c.post(
                "/api/organize/preview",
                json={
                    "folder_template": "{year}/{month:02}/{source_context}/{format}",
                    "use_source_path_context": True,
                },
            )
        ).json()
        assert any("Krakow Weekend" in f["folder"] for f in prev["folders"])
