"""Build assets (bundles of files) and fill them from extracted metadata."""

from __future__ import annotations

import json
import os
from collections import defaultdict
from collections.abc import Callable
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session, sessionmaker

from photos_organizer.db.models import Asset, Description, File, SourceFolder
from photos_organizer.llm.path_labels import normalize_rel_dir
from photos_organizer.metadata.dates import resolve_date
from photos_organizer.metadata.exif import extract_gps, read_metadata

_RANK = {"raw": 0, "photo": 1, "video": 2, "sidecar": 3}
_DATE_RANK = {"exif": 0, "quicktime": 1, "filename": 2, "path": 3, "mtime": 4}


def extract_metadata(
    sf: sessionmaker[Session],
    exiftool: str,
    checkpoint: Callable[[], None] = lambda: None,
    on_progress: Callable[[int, int], None] = lambda d, t: None,
    batch: int = 100,
) -> int:
    """Run exiftool for files without metadata. Idempotent: only files with meta_json NULL."""
    with sf() as s:
        todo = [
            (f.id, f.path)
            for f in s.query(File).filter(File.meta_json.is_(None), File.kind != "sidecar")
        ]
        sidecars = s.query(File).filter(File.meta_json.is_(None), File.kind == "sidecar").all()
        for f in sidecars:
            f.meta_json = "{}"
        s.commit()
    done = 0
    for i in range(0, len(todo), batch):
        checkpoint()
        chunk = todo[i : i + batch]
        meta = read_metadata([p for _, p in chunk], exiftool, batch=batch)
        with sf() as s:
            for fid, path in chunk:
                row = s.get(File, fid)
                if row is not None:
                    row.meta_json = json.dumps(meta.get(path, {}))
            s.commit()
        done += len(chunk)
        on_progress(done, len(todo))
    return done


def _num(meta: dict[str, Any], *keys: str) -> int | None:
    for k in keys:
        v = meta.get(k)
        if isinstance(v, (int, float)) and v > 0:
            return int(v)
    return None


def _camera(meta: dict[str, Any]) -> str | None:
    make = str(meta.get("Make") or "").strip()
    model = str(meta.get("Model") or "").strip()
    if not model and not make:
        return None
    if model.lower().startswith(make.lower()):
        return model
    return f"{make} {model}".strip()


def _bundle_key(path: str) -> tuple[str, str]:
    p = Path(path)
    return os.path.normcase(str(p.parent)), p.stem.lower()


def build_assets(sf: sessionmaker[Session]) -> dict[str, int]:
    """Group files by (folder, stem) into assets and (re)fill asset fields from metadata."""
    stats = {"assets": 0, "created": 0, "merged": 0, "orphans_removed": 0}
    with sf() as s:
        sources = {x.id: x.path for x in s.query(SourceFolder).all()}
        groups: dict[tuple[str, str], list[File]] = defaultdict(list)
        for f in s.query(File):
            groups[_bundle_key(f.path)].append(f)
        for files in groups.values():
            media = [f for f in files if f.kind != "sidecar"]
            if not media:
                continue  # sidecar without a main file is ignored
            files.sort(key=lambda f: (_RANK[f.kind], f.path))
            ids = sorted({f.asset_id for f in files if f.asset_id is not None})
            if ids:
                asset = s.get(Asset, ids[0])
                assert asset is not None
                for other_id in ids[1:]:
                    for f in s.query(File).filter(File.asset_id == other_id):
                        f.asset_id = asset.id
                    stats["merged"] += 1
            else:
                asset = Asset()
                s.add(asset)
                s.flush()
                stats["created"] += 1
            for f in files:
                f.asset_id = asset.id
            _fill_asset(asset, media, sources)
            stats["assets"] += 1
        s.flush()
        # drop assets that lost all their files (files removed from disk or merged)
        live = {r[0] for r in s.query(File.asset_id).filter(File.asset_id.isnot(None)).distinct()}
        orphan_ids = [aid for (aid,) in s.query(Asset.id).all() if aid not in live]
        for i in range(0, len(orphan_ids), 500):
            chunk = orphan_ids[i : i + 500]
            s.query(Description).filter(Description.asset_id.in_(chunk)).delete(
                synchronize_session=False
            )
            s.query(Asset).filter(Asset.id.in_(chunk)).delete(synchronize_session=False)
        stats["orphans_removed"] = len(orphan_ids)
        s.commit()
    return stats


def _fill_asset(
    asset: Asset, media: list[File], sources: dict[int, str] | None = None
) -> None:
    metas = [(f, json.loads(f.meta_json or "{}")) for f in media]
    primary_file, primary = metas[0]
    asset.media_kind = "video" if primary_file.kind == "video" else "photo"
    # date: pick highest-confidence source (exif > quicktime > filename > path > mtime)
    best: tuple[Any, str] | None = None
    src_map = sources or {}
    for f, m in metas:
        rd = normalize_rel_dir(f.path, src_map.get(f.source_id, ""))
        dt, src = resolve_date(m, Path(f.path).name, f.mtime, rel_dir=rd)
        if best is None or _DATE_RANK.get(src, 99) < _DATE_RANK.get(best[1], 99):
            best = (dt, src)
        if best[1] == "exif":
            break
    assert best is not None
    asset.taken_at, asset.date_source = best
    asset.width = _num(primary, "SourceImageWidth", "ExifImageWidth", "ImageWidth")
    asset.height = _num(primary, "SourceImageHeight", "ExifImageHeight", "ImageHeight")
    if primary.get("Orientation") in (5, 6, 7, 8) and asset.width and asset.height:
        asset.width, asset.height = asset.height, asset.width
    asset.camera = next((c for _, m in metas if (c := _camera(m))), None)
    dur = primary.get("Duration")
    asset.duration = float(dur) if isinstance(dur, (int, float)) else None
    if asset.loc_source != "manual":
        for _, m in metas:
            gps = extract_gps(m)
            if gps:
                asset.lat, asset.lon = gps
                asset.loc_source = "gps"
                break
        else:
            if asset.loc_source == "gps":  # GPS disappeared from the files
                asset.lat = asset.lon = None
                asset.loc_source = None
