"""Events, locations, manual edits, split/merge, and map endpoints."""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session, sessionmaker

from photos_organizer.api.routes_library import asset_dict
from photos_organizer.config import Settings
from photos_organizer.db.models import Asset, EventGroup, File, LlmResult, SourceFolder
from photos_organizer.dedup.rules import excluded_duplicate_asset_ids
from photos_organizer.events.naming import deduplicate_group_name, location_group_name
from photos_organizer.events.propagation import regeocode_event_from_gps
from photos_organizer.geo.nominatim import NominatimClient
from photos_organizer.llm.path_labels import normalize_rel_dir

router = APIRouter(prefix="/api", tags=["events"])


def _sf(request: Request) -> sessionmaker[Session]:
    sf: sessionmaker[Session] = request.app.state.session_factory
    return sf


class LocationUpdate(BaseModel):
    name: str | None = None
    country: str | None = None
    region: str | None = None
    city: str | None = None
    place: str | None = None


class RenameBody(BaseModel):
    name: str


class SplitBody(BaseModel):
    asset_ids: list[int]


class MergeBody(BaseModel):
    target_group_id: int


class MergeManyBody(BaseModel):
    group_ids: list[int]
    target_group_id: int | None = None
    name: str | None = None


@router.get("/events")
def list_events(
    request: Request,
    status: str | None = None,
    offset: int = 0,
    limit: int = 50,
) -> dict[str, object]:
    limit = max(1, min(limit, 200))
    with _sf(request)() as s:
        excluded_ids = excluded_duplicate_asset_ids(s)
        sources = {x.id: x.path for x in s.query(SourceFolder).all()}
        q = s.query(EventGroup)
        if status:
            q = q.filter(EventGroup.status == status)
        all_groups = q.order_by(EventGroup.start.asc(), EventGroup.id.asc()).all()
        if excluded_ids:
            active_group_ids = {
                egid
                for aid, egid in s.query(Asset.id, Asset.event_group_id)
                .filter(Asset.event_group_id.isnot(None))
                .all()
                if aid not in excluded_ids
            }
            all_groups = [g for g in all_groups if g.id in active_group_ids]
        total = len(all_groups)
        groups = all_groups[offset : offset + limit]
        items: list[dict[str, object]] = []
        for g in groups:
            members = [
                m
                for m in s.query(Asset)
                .filter(Asset.event_group_id == g.id)
                .order_by(Asset.taken_at.asc(), Asset.id.asc())
                .all()
                if m.id not in excluded_ids
            ]
            loc = json.loads(g.location_json) if g.location_json else None
            if loc is None and members:
                first = next((m for m in members if m.country or m.city or m.place), members[0])
                if first.country or first.city or first.place:
                    loc = {
                        "country": first.country,
                        "region": first.region,
                        "city": first.city,
                        "place": first.place,
                    }
            member_ids = [m.id for m in members]
            source_folders: list[str] = []
            if member_ids:
                folder_set: set[str] = set()
                for f in (
                    s.query(File)
                    .filter(File.asset_id.in_(member_ids), File.kind != "sidecar")
                    .all()
                ):
                    rel = normalize_rel_dir(f.path, sources.get(f.source_id, ""))
                    folder_set.add(rel if rel else ".")
                source_folders = sorted(folder_set)
            items.append(
                {
                    "id": g.id,
                    "name": g.name,
                    "start": g.start.isoformat() if g.start else None,
                    "end": g.end.isoformat() if g.end else None,
                    "status": g.status,
                    "location": loc,
                    "count": len(members),
                    "has_gps": any(m.lat is not None and m.lon is not None for m in members),
                    "cover_asset_ids": [m.id for m in members[:4]],
                    "loc_sources": sorted({m.loc_source or "none" for m in members}),
                    "source_folders": source_folders,
                }
            )
        return {"total": total, "items": items}


@router.get("/events/{group_id}")
def get_event(
    group_id: int, request: Request, offset: int = 0, limit: int = 120
) -> dict[str, object]:
    limit = max(1, min(limit, 500))
    offset = max(0, offset)
    with _sf(request)() as s:
        excluded_ids = excluded_duplicate_asset_ids(s)
        g = s.get(EventGroup, group_id)
        if g is None:
            raise HTTPException(404, "Event group not found")
        all_members = [
            m
            for m in s.query(Asset)
            .filter(Asset.event_group_id == g.id)
            .order_by(Asset.taken_at.asc(), Asset.id.asc())
            .all()
            if m.id not in excluded_ids
        ]
        total_members = len(all_members)
        members = all_members[offset : offset + limit]
        member_ids = [m.id for m in members]
        files_by_asset: dict[int, list[File]] = defaultdict(list)
        if member_ids:
            for f in s.query(File).filter(File.asset_id.in_(member_ids)).all():
                if f.asset_id is not None:
                    files_by_asset[f.asset_id].append(f)
        return {
            "id": g.id,
            "name": g.name,
            "start": g.start.isoformat() if g.start else None,
            "end": g.end.isoformat() if g.end else None,
            "status": g.status,
            "location": json.loads(g.location_json) if g.location_json else None,
            "total_members": total_members,
            "offset": offset,
            "limit": limit,
            "members": [asset_dict(m, files_by_asset.get(m.id, [])) for m in members],
        }


@router.patch("/events/{group_id}/location")
def update_event_location(
    group_id: int, body: LocationUpdate, request: Request
) -> dict[str, object]:
    with _sf(request)() as s:
        g = s.get(EventGroup, group_id)
        if g is None:
            raise HTTPException(404, "Event group not found")
        if body.name is not None:
            g.name = body.name.strip() or None
        loc = {
            "country": body.country,
            "region": body.region,
            "city": body.city,
            "place": body.place,
        }
        g.location_json = json.dumps(loc)
        g.status = "manual"
        for m in s.query(Asset).filter(Asset.event_group_id == g.id):
            m.country = body.country
            m.region = body.region
            m.city = body.city
            m.place = body.place
            m.loc_source = "manual"
        s.commit()
    return {"status": "manual", "name": g.name, "location": loc}


@router.patch("/events/{group_id}/name")
def rename_event(group_id: int, body: RenameBody, request: Request) -> dict[str, object]:
    cleaned = body.name.strip()
    if not cleaned:
        raise HTTPException(422, "Event name cannot be empty")
    with _sf(request)() as s:
        g = s.get(EventGroup, group_id)
        if g is None:
            raise HTTPException(404, "Event group not found")
        g.name = cleaned
        s.commit()
        return {"id": g.id, "name": g.name}


@router.post("/events/{group_id}/geocode")
def geocode_event(group_id: int, request: Request) -> dict[str, object]:
    settings: Settings = request.app.state.settings
    sf = _sf(request)
    nom = NominatimClient(sf) if settings.nominatim_enabled else None
    try:
        return regeocode_event_from_gps(sf, group_id, settings.grouping, nominatim=nom)
    except KeyError:
        raise HTTPException(404, "Event group not found") from None
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None


@router.post("/events/{group_id}/split")
def split_event(group_id: int, body: SplitBody, request: Request) -> dict[str, int]:
    if not body.asset_ids:
        raise HTTPException(422, "asset_ids must not be empty")
    with _sf(request)() as s:
        g = s.get(EventGroup, group_id)
        if g is None:
            raise HTTPException(404, "Event group not found")
        moving = (
            s.query(Asset)
            .filter(Asset.event_group_id == group_id, Asset.id.in_(body.asset_ids))
            .all()
        )
        if not moving:
            raise HTTPException(422, "No matching assets in group")
        times = [m.taken_at for m in moving if isinstance(m.taken_at, datetime)]
        new_start = min(times) if times else None
        new_grp = EventGroup(
            start=new_start,
            end=max(times) if times else None,
            status="llm_pending",
        )
        s.add(new_grp)
        s.flush()
        loc_member = next(
            (m for m in moving if m.city or m.place or m.region or m.country),
            None,
        )
        loc = (
            {
                "country": loc_member.country,
                "region": loc_member.region,
                "city": loc_member.city,
                "place": loc_member.place,
            }
            if loc_member is not None
            else None
        )
        candidate = location_group_name(loc, start=new_start, group_id=new_grp.id)
        new_grp.name = deduplicate_group_name(s, candidate, exclude_id=new_grp.id)
        for m in moving:
            m.event_group_id = new_grp.id
        # Update original group bounds
        remaining = s.query(Asset).filter(Asset.event_group_id == group_id).all()
        rem_times = [m.taken_at for m in remaining if isinstance(m.taken_at, datetime)]
        g.start = min(rem_times) if rem_times else None
        g.end = max(rem_times) if rem_times else None
        s.commit()
        return {"new_group_id": new_grp.id}


@router.post("/events/merge")
def merge_many_events(body: MergeManyBody, request: Request) -> dict[str, int]:
    ids = list(dict.fromkeys(body.group_ids))
    if len(ids) < 2:
        raise HTTPException(422, "Select at least 2 groups to merge")
    with _sf(request)() as s:
        groups = [s.get(EventGroup, gid) for gid in ids]
        if any(g is None for g in groups):
            raise HTTPException(404, "One or more groups not found")
        valid_groups: list[EventGroup] = [g for g in groups if g is not None]
        if body.target_group_id is not None and body.target_group_id in ids:
            dst = next(g for g in valid_groups if g.id == body.target_group_id)
        else:
            dst = next(
                (g for g in valid_groups if g.location_json or g.name),
                valid_groups[0],
            )
        if body.name is not None and body.name.strip():
            dst.name = body.name.strip()
        elif not dst.name:
            dst.name = next((g.name for g in valid_groups if g.name), None)
        if not dst.location_json:
            donor = next((g for g in valid_groups if g.location_json), None)
            if donor is not None:
                dst.location_json = donor.location_json
                dst.status = donor.status

        for g in valid_groups:
            if g.id == dst.id:
                continue
            for m in s.query(Asset).filter(Asset.event_group_id == g.id):
                m.event_group_id = dst.id
            s.query(LlmResult).filter(LlmResult.event_group_id == g.id).update(
                {LlmResult.event_group_id: dst.id}
            )
            s.delete(g)

        all_members = s.query(Asset).filter(Asset.event_group_id == dst.id).all()
        times = [m.taken_at for m in all_members if isinstance(m.taken_at, datetime)]
        dst.start = min(times) if times else None
        dst.end = max(times) if times else None
        if dst.location_json:
            loc = json.loads(dst.location_json)
            for m in all_members:
                if m.loc_source is None:
                    m.country = loc.get("country")
                    m.region = loc.get("region")
                    m.city = loc.get("city")
                    m.place = loc.get("place")
                    m.loc_source = "propagated"
        s.commit()
        return {"merged_into": dst.id, "count": len(all_members)}


@router.post("/events/{group_id}/merge")
def merge_events(group_id: int, body: MergeBody, request: Request) -> dict[str, int]:
    if group_id == body.target_group_id:
        raise HTTPException(422, "Cannot merge group with itself")
    with _sf(request)() as s:
        src = s.get(EventGroup, group_id)
        dst = s.get(EventGroup, body.target_group_id)
        if src is None or dst is None:
            raise HTTPException(404, "Group not found")
        for m in s.query(Asset).filter(Asset.event_group_id == src.id):
            m.event_group_id = dst.id
        s.query(LlmResult).filter(LlmResult.event_group_id == src.id).update(
            {LlmResult.event_group_id: dst.id}
        )
        all_members = s.query(Asset).filter(Asset.event_group_id == dst.id).all()
        times = [m.taken_at for m in all_members if isinstance(m.taken_at, datetime)]
        dst.start = min(times) if times else None
        dst.end = max(times) if times else None
        s.delete(src)
        s.commit()
        return {"merged_into": dst.id}


@router.get("/map")
def map_points(request: Request) -> list[dict[str, object]]:
    with _sf(request)() as s:
        excluded_ids = excluded_duplicate_asset_ids(s)
        rows = [
            a
            for a in s.query(Asset)
            .filter(Asset.lat.isnot(None), Asset.lon.isnot(None))
            .order_by(Asset.taken_at.asc())
            .all()
            if a.id not in excluded_ids
        ]
        return [
            {
                "id": a.id,
                "lat": a.lat,
                "lon": a.lon,
                "city": a.city,
                "country": a.country,
                "place": a.place,
                "taken_at": a.taken_at.isoformat() if a.taken_at else None,
            }
            for a in rows
        ]
