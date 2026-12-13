"""Database session, SQLite pragmas, sqlite-vec and FTS5 setup."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

import sqlite_vec
from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker

from photos_organizer.db.models import Base

EMBEDDING_DIM = 1024


def make_engine(db_path: Path | str) -> Engine:
    if str(db_path) != ":memory:":
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False, "timeout": 15.0},
    )

    @event.listens_for(engine, "connect")
    def _on_connect(dbapi_conn: sqlite3.Connection, _rec: Any) -> None:
        dbapi_conn.enable_load_extension(True)
        sqlite_vec.load(dbapi_conn)
        dbapi_conn.enable_load_extension(False)
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA busy_timeout=15000")
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    return engine


def init_db(engine: Engine) -> None:
    Base.metadata.create_all(engine)
    with engine.begin() as conn:
        cols = {row[1] for row in conn.execute(text("PRAGMA table_info(dup_group)")).fetchall()}
        if "kept_asset_ids_json" not in cols:
            conn.execute(text("ALTER TABLE dup_group ADD COLUMN kept_asset_ids_json TEXT"))
        ev_cols = {
            row[1] for row in conn.execute(text("PRAGMA table_info(event_group)")).fetchall()
        }
        if "name" not in ev_cols:
            conn.execute(text("ALTER TABLE event_group ADD COLUMN name VARCHAR(256)"))
        conn.execute(
            text(
                f"CREATE VIRTUAL TABLE IF NOT EXISTS vec_descriptions "
                f"USING vec0(asset_id integer primary key, embedding float[{EMBEDDING_DIM}])"
            )
        )
        conn.execute(text("CREATE VIRTUAL TABLE IF NOT EXISTS fts_descriptions USING fts5(text)"))


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(engine, expire_on_commit=False)
