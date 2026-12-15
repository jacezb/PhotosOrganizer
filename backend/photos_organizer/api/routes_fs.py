"""Filesystem browsing endpoints for selecting source and target folders."""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session, sessionmaker

from photos_organizer.db.models import SourceFolder
from photos_organizer.organize.sanitize import _RESERVED as WINDOWS_RESERVED

router = APIRouter(prefix="/api/fs", tags=["fs"])

_SKIP_SYSTEM_DIRS = frozenset({"$recycle.bin", "system volume information"})


class MkdirIn(BaseModel):
    parent: str
    name: str


def _sf(request: Request) -> sessionmaker[Session]:
    sf: sessionmaker[Session] = request.app.state.session_factory
    return sf


def _get_roots() -> list[dict[str, str]]:
    roots: list[dict[str, str]] = []
    home = Path.home()
    if home.is_dir():
        roots.append({"label": "Home", "path": str(home)})
    pictures = home / "Pictures"
    if pictures.is_dir():
        roots.append({"label": "Pictures", "path": str(pictures)})
    desktop = home / "Desktop"
    if desktop.is_dir():
        roots.append({"label": "Desktop", "path": str(desktop)})

    if os.name == "nt":
        drives = os.listdrives() if hasattr(os, "listdrives") else []
        for d in drives:
            roots.append({"label": d.rstrip("\\"), "path": d})
    else:
        roots.append({"label": "/", "path": "/"})
    return roots


@router.get("/browse")
def browse_fs(
    path: str | None = Query(default=None, description="Directory path to list; omit for roots/drives."),
) -> dict[str, object]:
    roots = _get_roots()
    if not path or not path.strip():
        return {
            "current": None,
            "parent": None,
            "roots": roots,
            "entries": [{"name": r["label"], "path": r["path"]} for r in roots],
        }

    target = Path(path.strip())
    if not target.exists() or not target.is_dir():
        raise HTTPException(422, "Folder does not exist")

    try:
        resolved = target.resolve()
    except OSError as exc:
        raise HTTPException(422, f"Invalid folder path: {exc}") from None

    parent_path = resolved.parent
    parent = None if parent_path == resolved else str(parent_path)

    entries: list[dict[str, str]] = []
    try:
        with os.scandir(resolved) as it:
            for entry in it:
                if entry.name.lower() in _SKIP_SYSTEM_DIRS:
                    continue
                try:
                    if entry.is_dir(follow_symlinks=False):
                        entries.append({"name": entry.name, "path": entry.path})
                except OSError:
                    continue
    except PermissionError:
        raise HTTPException(403, "Permission denied") from None
    except OSError as exc:
        raise HTTPException(422, f"Cannot read folder: {exc}") from None

    entries.sort(key=lambda e: e["name"].casefold())
    return {
        "current": str(resolved),
        "parent": parent,
        "roots": roots,
        "entries": entries,
    }


@router.post("/mkdir", status_code=201)
def create_folder(body: MkdirIn, request: Request) -> dict[str, str]:
    name = body.name.strip()
    if (
        not name
        or name in {".", ".."}
        or any(sep in name for sep in ("/", "\\", ":"))
        or name.upper().split(".")[0] in WINDOWS_RESERVED
    ):
        raise HTTPException(422, "Invalid folder name")

    parent = Path(body.parent.strip())
    if not parent.is_dir():
        raise HTTPException(422, "Parent folder does not exist")

    resolved_parent = parent.resolve()
    with _sf(request)() as s:
        for src in s.query(SourceFolder).all():
            sr = Path(src.path).resolve()
            if resolved_parent == sr or sr in resolved_parent.parents:
                raise HTTPException(422, "Cannot create folders inside a source folder")

    new_dir = resolved_parent / name
    if new_dir.exists():
        raise HTTPException(409, "Folder already exists")
    try:
        new_dir.mkdir()
    except OSError as exc:
        raise HTTPException(422, f"Could not create folder: {exc}") from None
    return {"path": str(new_dir)}
