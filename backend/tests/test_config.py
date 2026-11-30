from pathlib import Path

import pytest

from photos_organizer.config import DEFAULT_TEMPLATE, Settings


def test_defaults() -> None:
    s = Settings()
    assert s.port == 8765
    assert s.folder_template == DEFAULT_TEMPLATE
    assert s.folder_template.rstrip().endswith("{format}")  # format is the last level
    assert s.db_path.name == "photos.db"


def test_env_override(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("PHOTOS_ORGANIZER_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("PHOTOS_ORGANIZER_GROUPING__MAX_GAP_HOURS", "5")
    s = Settings()
    assert s.data_dir == tmp_path
    assert s.grouping.max_gap_hours == 5
