"""Semantic + keyword hybrid search endpoint."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Request
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from photos_organizer.config import Settings
from photos_organizer.search.embedder import Embedder, make_embedder
from photos_organizer.search.index import hybrid_search

router = APIRouter(prefix="/api", tags=["search"])


def _get_embedder(request: Request) -> Embedder:
    emb: Embedder | None = getattr(request.app.state, "embedder", None)
    if emb is None:
        settings: Settings = request.app.state.settings
        emb = make_embedder(settings.embedding_model)
        request.app.state.embedder = emb
    return emb


@router.get("/search")
def search(
    request: Request,
    q: str,
    country: str | None = None,
    city: str | None = None,
    media_kind: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    limit: int = 60,
) -> dict[str, object]:
    engine: Engine = request.app.state.engine
    sf: sessionmaker[Session] = request.app.state.session_factory
    df = datetime.fromisoformat(date_from) if date_from else None
    dt = datetime.fromisoformat(date_to) if date_to else None
    hits = hybrid_search(
        engine,
        sf,
        _get_embedder(request),
        q,
        limit=max(1, min(limit, 200)),
        country=country or None,
        city=city or None,
        media_kind=media_kind or None,
        date_from=df,
        date_to=dt,
    )
    return {"total": len(hits), "items": hits}
