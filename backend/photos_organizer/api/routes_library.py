"""Library browsing: assets, thumbnails, statistics, reports."""

from __future__ import annotations

import asyncio
import base64
import os
import threading
from collections import defaultdict
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, PlainTextResponse
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session, sessionmaker

from photos_organizer.config import Settings
from photos_organizer.db.models import Asset, DupGroup, EventGroup, File
from photos_organizer.jobs.pipeline import inventory_path
from photos_organizer.reports.originals import write_inventory, write_move_script
from photos_organizer.scanning.images import make_thumbnail, thumb_cache_key, thumb_cache_path

router = APIRouter(prefix="/api", tags=["library"])

_THUMB_POOL = ThreadPoolExecutor(max_workers=min(8, os.cpu_count() or 4))


class ThumbBatchRequest(BaseModel):
    asset_ids: list[int] = Field(default_factory=list, max_length=60)


def _sf(request: Request) -> sessionmaker[Session]:
    sf: sessionmaker[Session] = request.app.state.session_factory
    return sf


def _settings(request: Request) -> Settings:
    s: Settings = request.app.state.settings
    return s


def _media_files(files: list[File]) -> list[File]:
    media = [f for f in files if f.kind != "sidecar"]
    media.sort(key=lambda f: {"photo": 0, "raw": 1, "video": 2}.get(f.kind, 3))
    return media


def asset_dict(a: Asset, files: list[File]) -> dict[str, object]:
    media = _media_files(files)
    thumb_url = (
        f"/api/thumbs/{a.id}?v={thumb_cache_key(media[0].path, media[0].size, media[0].mtime)}"
        if media
        else f"/api/thumbs/{a.id}"
    )
    return {
        "id": a.id,
        "taken_at": a.taken_at.isoformat() if a.taken_at else None,
        "date_source": a.date_source,
        "media_kind": a.media_kind,
        "lat": a.lat,
        "lon": a.lon,
        "loc_source": a.loc_source,
        "country": a.country,
        "region": a.region,
        "city": a.city,
        "place": a.place,
        "width": a.width,
        "height": a.height,
        "camera": a.camera,
        "dup_group_id": a.dup_group_id,
        "event_group_id": a.event_group_id,
        "thumb_url": thumb_url,
        "files": [{"path": f.path, "size": f.size, "kind": f.kind} for f in files],
    }


@router.get("/stats")
def stats(request: Request) -> dict[str, int]:
    with _sf(request)() as s:
        return {
            "files": s.query(func.count(File.id)).scalar() or 0,
            "assets": s.query(func.count(Asset.id)).scalar() or 0,
            "with_gps": s.query(func.count(Asset.id)).filter(Asset.lat.isnot(None)).scalar() or 0,
            "no_location": s.query(func.count(Asset.id)).filter(Asset.loc_source.is_(None)).scalar()
            or 0,
            "duplicate_groups": s.query(func.count(DupGroup.id)).scalar() or 0,
            "pending_duplicate_groups": s.query(func.count(DupGroup.id))
            .filter(DupGroup.status == "pending")
            .scalar()
            or 0,
            "event_groups": s.query(func.count(EventGroup.id)).scalar() or 0,
        }


@router.get("/assets")
def list_assets(
    request: Request, offset: int = 0, limit: int = 60, has_location: bool | None = None
) -> dict[str, object]:
    limit = max(1, min(limit, 500))
    with _sf(request)() as s:
        q = s.query(Asset)
        if has_location is True:
            q = q.filter(Asset.loc_source.isnot(None))
        elif has_location is False:
            q = q.filter(Asset.loc_source.is_(None))
        total = q.count()
        rows = q.order_by(Asset.taken_at, Asset.id).offset(offset).limit(limit).all()
        ids = [a.id for a in rows]
        files: dict[int, list[File]] = {i: [] for i in ids}
        for f in s.query(File).filter(File.asset_id.in_(ids)):
            files[f.asset_id or 0].append(f)
        return {"total": total, "items": [asset_dict(a, files[a.id]) for a in rows]}


@router.get("/thumbs/{asset_id}")
def thumb(asset_id: int, request: Request, v: str | None = None) -> FileResponse:
    settings = _settings(request)
    with _sf(request)() as s:
        a = s.get(Asset, asset_id)
        if a is None:
            raise HTTPException(404, "No such asset")
        files = _media_files(
            s.query(File).filter(File.asset_id == asset_id, File.kind != "sidecar").all()
        )
        candidates = [(f.path, f.kind, f.size, f.mtime) for f in files]
    thumbs_dir = settings.data_dir / "thumbs"
    cache_header = (
        "public, max-age=31536000, immutable" if v else "no-cache, no-store, must-revalidate"
    )
    for path, kind, size, mtime in candidates:
        dest = thumb_cache_path(thumbs_dir, path, size, mtime)
        try:
            make_thumbnail(path, kind, dest, settings.thumbnail_size)
            return FileResponse(dest, media_type="image/jpeg", headers={"Cache-Control": cache_header})
        except Exception:  # noqa: BLE001 - try next member of the bundle
            continue
    raise HTTPException(404, "No thumbnail available")


@router.post("/thumbs/batch")
async def thumbs_batch(body: ThumbBatchRequest, request: Request) -> dict[str, dict[str, str]]:
    """Generate/load up to 60 thumbnails in parallel and return base64 JPEG data URLs.

    Disconnect-aware: cancels pending thumbnail work immediately if the client aborts.
    """
    ids = list(dict.fromkeys(body.asset_ids))[:60]
    if not ids:
        return {"thumbs": {}}

    settings = _settings(request)
    thumbs_dir = settings.data_dir / "thumbs"
    thumb_size = settings.thumbnail_size

    by_asset: dict[int, list[tuple[str, str, int, float]]] = defaultdict(list)
    with _sf(request)() as s:
        files = s.query(File).filter(File.asset_id.in_(ids), File.kind != "sidecar").all()
        grouped: dict[int, list[File]] = defaultdict(list)
        for f in files:
            if f.asset_id is not None:
                grouped[f.asset_id].append(f)
        for aid, flist in grouped.items():
            by_asset[aid] = [
                (f.path, f.kind, f.size, f.mtime) for f in _media_files(flist)
            ]

    thumbs: dict[str, str] = {}
    uncached_ids: list[int] = []

    # Fast path: read already-cached thumbnails immediately without waiting behind uncached decodes
    for aid in ids:
        found_cached = False
        for path, _kind, size, mtime in by_asset.get(aid, ()):
            dest = thumb_cache_path(thumbs_dir, path, size, mtime)
            try:
                if dest.is_file() and dest.stat().st_size > 0:
                    data = dest.read_bytes()
                    thumbs[str(aid)] = (
                        f"data:image/jpeg;base64,{base64.b64encode(data).decode('ascii')}"
                    )
                    found_cached = True
                    break
            except OSError:
                continue
        if not found_cached and aid in by_asset:
            uncached_ids.append(aid)

    if not uncached_ids:
        return {"thumbs": thumbs}

    cancel_event = threading.Event()

    def _build_one(aid: int) -> tuple[int, str | None]:
        if cancel_event.is_set():
            return aid, None
        for path, kind, size, mtime in by_asset.get(aid, ()):
            if cancel_event.is_set():
                return aid, None
            dest = thumb_cache_path(thumbs_dir, path, size, mtime)
            try:
                make_thumbnail(path, kind, dest, thumb_size)
                if cancel_event.is_set():
                    return aid, None
                data = dest.read_bytes()
                return aid, f"data:image/jpeg;base64,{base64.b64encode(data).decode('ascii')}"
            except Exception:  # noqa: BLE001
                continue
        return aid, None

    pending: list[Future[tuple[int, str | None]]] = [
        _THUMB_POOL.submit(_build_one, aid) for aid in uncached_ids
    ]

    while pending:
        if await request.is_disconnected():
            cancel_event.set()
            for fut in pending:
                fut.cancel()
            return {"thumbs": thumbs}

        still_pending: list[Future[tuple[int, str | None]]] = []
        for fut in pending:
            if fut.done():
                try:
                    aid, url = fut.result()
                    if url is not None:
                        thumbs[str(aid)] = url
                except Exception:  # noqa: BLE001
                    pass
            else:
                still_pending.append(fut)
        pending = still_pending
        if pending:
            await asyncio.sleep(0.05)

    return {"thumbs": thumbs}


@router.get("/reports/originals.csv")
def originals_csv(request: Request) -> FileResponse:
    settings = _settings(request)
    dest = inventory_path(settings)
    write_inventory(_sf(request), dest)
    return FileResponse(dest, media_type="text/csv", filename="originals_inventory.csv")


@router.get("/reports/originals-move-script.ps1")
def originals_script(request: Request) -> PlainTextResponse:
    settings = _settings(request)
    inv = inventory_path(settings)
    write_inventory(_sf(request), inv)
    script = write_move_script(Path(inv).with_name("move_originals_to_backup.ps1"), inv)
    return PlainTextResponse(
        script.read_text(encoding="utf-8-sig"),
        headers={"Content-Disposition": 'attachment; filename="move_originals_to_backup.ps1"'},
    )
