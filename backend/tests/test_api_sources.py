from pathlib import Path

import httpx
from fastapi import FastAPI


def client(app: FastAPI) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


async def test_sources_crud_never_touches_disk(app: FastAPI, tmp_path: Path) -> None:
    folder = tmp_path / "photos"
    folder.mkdir()
    (folder / "a.jpg").write_bytes(b"x")
    async with client(app) as c:
        assert (
            await c.post("/api/sources", json={"path": str(tmp_path / "nope")})
        ).status_code == 422
        r = await c.post("/api/sources", json={"path": str(folder)})
        assert r.status_code == 201
        assert (await c.post("/api/sources", json={"path": str(folder)})).status_code == 409
        assert len((await c.get("/api/sources")).json()) == 1
        assert (await c.delete(f"/api/sources/{r.json()['id']}")).status_code == 204
        assert (await c.get("/api/sources")).json() == []
    assert (folder / "a.jpg").read_bytes() == b"x"  # original untouched


async def test_jobs_endpoint(app: FastAPI) -> None:
    async with client(app) as c:
        r = await c.get("/api/jobs")
        assert r.status_code == 200 and r.json()["jobs"] == []
        assert (await c.post("/api/jobs", json={"kind": "nope"})).status_code == 404
