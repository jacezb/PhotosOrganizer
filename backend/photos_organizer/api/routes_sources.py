"""Source and target folder endpoints. Source folders are only ever read."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session, sessionmaker

from photos_organizer.db.models import SourceFolder

router = APIRouter(prefix="/api/sources", tags=["sources"])


class SourceIn(BaseModel):
    path: str


class SourceOut(BaseModel):
    id: int
    path: str


def _sf(request: Request) -> sessionmaker[Session]:
    sf: sessionmaker[Session] = request.app.state.session_factory
    return sf


@router.get("")
def list_sources(request: Request) -> list[SourceOut]:
    with _sf(request)() as s:
        return [
            SourceOut(id=x.id, path=x.path) for x in s.query(SourceFolder).order_by(SourceFolder.id)
        ]


@router.post("", status_code=201)
def add_source(body: SourceIn, request: Request) -> SourceOut:
    p = Path(body.path)
    if not p.is_dir():
        raise HTTPException(422, "Folder does not exist")
    resolved = str(p.resolve())
    target = request.app.state.settings.target_dir
    if target is not None:
        t = Path(target).resolve()
        if t == Path(resolved) or t in Path(resolved).parents or Path(resolved) in t.parents:
            raise HTTPException(422, "Source and target folders must not contain each other")
    with _sf(request)() as s:
        if s.query(SourceFolder).filter_by(path=resolved).first():
            raise HTTPException(409, "Folder already added")
        src = SourceFolder(path=resolved)
        s.add(src)
        s.commit()
        return SourceOut(id=src.id, path=src.path)


@router.delete("/{source_id}", status_code=204)
def remove_source(source_id: int, request: Request) -> None:
    with _sf(request)() as s:
        src = s.get(SourceFolder, source_id)
        if src is None:
            raise HTTPException(404, "Not found")
        s.delete(src)  # removes only the DB record; the folder on disk is untouched
        s.commit()
