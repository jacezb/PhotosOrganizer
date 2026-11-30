import httpx
from fastapi import FastAPI

from photos_organizer.main import create_app


async def test_health(app: FastAPI) -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        r = await c.get("/api/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_create_app_is_importable() -> None:
    assert create_app
