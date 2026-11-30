"""End-to-end API test of the scan job on the synthetic library (runs exiftool)."""

from __future__ import annotations

import asyncio
from pathlib import Path

import httpx

from photos_organizer.config import Settings
from photos_organizer.main import create_app


async def test_scan_job_via_api(library: dict[str, Path], tmp_path: Path) -> None:
    root = library["A"].parent.parent
    app = create_app(Settings(data_dir=tmp_path / "data"))
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        assert (await c.post("/api/sources", json={"path": str(root)})).status_code == 201
        r = await c.post("/api/jobs", json={"kind": "scan"})
        assert r.status_code == 202
        job_id = r.json()["id"]
        for _ in range(100):
            jobs = (await c.get("/api/jobs")).json()["jobs"]
            job = next(j for j in jobs if j["id"] == job_id)
            if job["status"] not in ("running", "queued"):
                break
            await asyncio.sleep(0.2)
        assert job["status"] == "done", job
        stats = (await c.get("/api/stats")).json()
        assert stats["files"] > 15 and stats["with_gps"] >= 3
        listing = (await c.get("/api/assets?limit=100")).json()
        assert listing["total"] == stats["assets"]
        first = listing["items"][0]
        thumb = await c.get(f"/api/thumbs/{first['id']}")
        assert thumb.status_code == 200 and thumb.headers["content-type"] == "image/jpeg"
        csv = await c.get("/api/reports/originals.csv")
        assert csv.status_code == 200 and "IMG_20240712_101500.jpg" in csv.text
        script = await c.get("/api/reports/originals-move-script.ps1")
        assert "DryRun" in script.text
    assert (tmp_path / "data" / "reports" / "originals_inventory.csv").exists()
