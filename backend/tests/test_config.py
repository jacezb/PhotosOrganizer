from pathlib import Path

import pytest

from photos_organizer.config import DEFAULT_TEMPLATE, Settings


def test_defaults() -> None:
    s = Settings()
    assert s.port == 8765
    assert s.folder_template == DEFAULT_TEMPLATE
    assert "{event_name" in s.folder_template
    assert s.db_path.name == "photos.db"


def test_env_override(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("PHOTOS_ORGANIZER_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("PHOTOS_ORGANIZER_GROUPING__MAX_GAP_DAYS", "5")
    s = Settings()
    assert s.data_dir == tmp_path
    assert s.grouping.max_gap_days == 5


@pytest.mark.asyncio
async def test_settings_persisted_across_restarts(tmp_path: Path) -> None:
    import httpx

    from photos_organizer.main import create_app

    data_dir = tmp_path / "data"
    target_dir = tmp_path / "organized"
    app1 = create_app(Settings(data_dir=data_dir))
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app1), base_url="http://test"
    ) as c1:
        r = await c1.patch(
            "/api/settings",
            json={
                "target_dir": str(target_dir),
                "rename_files": True,
                "filename_template": "{date_compact}_{orig_stem}",
                "grouping_max_gap_days": 5.0,
                "grouping_by_meaningful_folder": False,
                "llm_provider": "mock",
            },
        )
        assert r.status_code == 200

    assert (data_dir / "settings.json").is_file()

    # Recreate app from defaults + data_dir (simulating server restart)
    app2 = create_app(Settings(data_dir=data_dir))
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app2), base_url="http://test"
    ) as c2:
        got = (await c2.get("/api/settings")).json()
        assert got["target_dir"] == str(target_dir)
        assert got["rename_files"] is True
        assert got["filename_template"] == "{date_compact}_{orig_stem}"
        assert got["grouping"]["max_gap_days"] == 5.0
        assert got["grouping"]["group_by_meaningful_folder"] is False
        assert got["llm"]["provider"] == "mock"
