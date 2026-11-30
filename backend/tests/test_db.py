import struct
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.orm import Session

from photos_organizer.db.models import Asset, File, SourceFolder
from photos_organizer.db.session import EMBEDDING_DIM, init_db, make_engine


def test_schema_and_vector_search(tmp_path: Path) -> None:
    engine = make_engine(tmp_path / "t.db")
    init_db(engine)
    init_db(engine)  # idempotent
    with Session(engine) as s:
        src = SourceFolder(path="C:/photos")
        asset = Asset(country="Poland", city="Krakow")
        s.add_all([src, asset])
        s.flush()
        s.add(
            File(
                path="C:/photos/a.jpg",
                size=1,
                mtime=0.0,
                kind="photo",
                source_id=src.id,
                asset_id=asset.id,
            )
        )
        s.commit()
        assert s.query(File).count() == 1

    def vec(x: float) -> bytes:
        return struct.pack(f"{EMBEDDING_DIM}f", *([x] + [0.0] * (EMBEDDING_DIM - 1)))

    with engine.begin() as c:
        c.execute(
            text("INSERT INTO vec_descriptions(asset_id, embedding) VALUES (1, :v)"),
            {"v": vec(1.0)},
        )
        c.execute(
            text("INSERT INTO vec_descriptions(asset_id, embedding) VALUES (2, :v)"),
            {"v": vec(5.0)},
        )
        row = c.execute(
            text(
                "SELECT asset_id FROM vec_descriptions WHERE embedding MATCH :q "
                "AND k = 1 ORDER BY distance"
            ),
            {"q": vec(1.2)},
        ).one()
        assert row[0] == 1
        c.execute(text("INSERT INTO fts_descriptions(rowid, text) VALUES (1, 'old town castle')"))
        hit = c.execute(
            text("SELECT rowid FROM fts_descriptions WHERE fts_descriptions MATCH 'castle'")
        ).one()
        assert hit[0] == 1
        mode = c.execute(text("PRAGMA journal_mode")).scalar()
        assert str(mode).lower() == "wal"
