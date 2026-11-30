from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from sqlalchemy.orm import Session, sessionmaker

from photos_organizer.config import Settings
from photos_organizer.db.models import SourceFolder
from photos_organizer.db.session import init_db, make_engine, make_session_factory
from photos_organizer.main import create_app
from tests.fixtures.make_library import make_library


@pytest.fixture
def app(tmp_path: Path) -> object:
    return create_app(Settings(data_dir=tmp_path / "data"))


@pytest.fixture(scope="session")
def library(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    """Synthetic library, generated once per test session (read-only for tests)."""
    return make_library(tmp_path_factory.mktemp("library"))


@pytest.fixture
def sf(tmp_path: Path) -> sessionmaker[Session]:
    engine = make_engine(tmp_path / "t.db")
    init_db(engine)
    return make_session_factory(engine)


@pytest.fixture
def add_source(sf: sessionmaker[Session]) -> Callable[[Path], int]:
    def _add(path: Path) -> int:
        with sf() as s:
            src = SourceFolder(path=str(path))
            s.add(src)
            s.commit()
            return src.id

    return _add
