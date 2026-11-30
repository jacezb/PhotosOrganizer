"""Events, locations, manual edits, split/merge, and map endpoints."""

from __future__ import annotations

import json
from datetime import datetime

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session, sessionmaker

from photos_organizer.api.routes_library import asset_dict
from photos_organizer.db.models import Asset, EventGroup, File

router = APIRouter(prefix="/api", tags=["events"])


def _sf(request: Request) -> sessionmaker[Session]:
    sf: sessionmaker[Session] = request.app.state.session_factory
    return sf


class LocationUpdate(BaseModel):
    country: str | None = None
    region: str | None = None
    city: str | None = None
    place: str | None = None


class SplitBody(BaseModel):
    asset_ids: list[int]


class MergeBody(BaseModel):
    target_group_id: int


@router.get("/events")
def list_events(
    request: Request,
    status: str | None = None,
    offset: int = 0,
    limit: int = 50,
) -> dict[str, object]:
    limit = max(1, min(limit, 200))
    with _sf(request)() as s:
        q = s.query(EventGroup)
        if status:
            q = q.filter(EventGroup.status == status)
        total = q.count()
        groups = (
            q.order_by(EventGroup.start.asc(), EventGroup.id.asc())
            .offset(offset)
            .limit(limit)
            .all()
        )
        items: list[dict[str, object]] = []
        for g in groups:
            members = (
                s.query(Asset)
                .filter(Asset.event_group_id == g.id)
                .order_by(Asset.taken_at.asc(), Asset.id.asc())
                .all()
            )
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
            items.append(
                {
                    "id": g.id,
                    "start": g.start.isoformat() if g.start else None,
                    "end": g.end.isoformat() if g.end else None,
                    "status": g.status,
                    "location": loc,
                    "count": len(members),
                    "cover_asset_ids": [m.id for m in members[:4]],
                    "loc_sources": sorted({m.loc_source or "none" for m in members}),
                }
            )
        return {"total": total, "items": items}


@router.get("/events/{group_id}")
def get_event(group_id: int, request: Request) -> dict[str, object]:
    with _sf(request)() as s:
        g = s.get(EventGroup, group_id)
        if g is None:
            raise HTTPException(404, "Event group not found")
        members = (
            s.query(Asset)
            .filter(Asset.event_group_id == g.id)
            .order_by(Asset.taken_at.asc(), Asset.id.asc())
            .all()
        )
        return {
            "id": g.id,
            "start": g.start.isoformat() if g.start else None,
            "end": g.end.isoformat() if g.end else None,
            "status": g.status,
            "location": json.loads(g.location_json) if g.location_json else None,
            "members": [
                asset_dict(m, s.query(File).filter(File.asset_id == m.id).all()) for m in members
            ],
        }


@router.patch("/events/{group_id}/location")
def update_event_location(
    group_id: int, body: LocationUpdate, request: Request
) -> dict[str, object]:
    with _sf(request)() as s:
        g = s.get(EventGroup, group_id)
        if g is None:
            raise HTTPException(404, "Event group not found")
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
    return {"status": "manual", "location": loc}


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
        new_grp = EventGroup(
            start=min(times) if times else None,
            end=max(times) if times else None,
            status="llm_pending",
        )
        s.add(new_grp)
        s.flush()
        for m in moving:
            m.event_group_id = new_grp.id
        # Update original group bounds
        remaining = s.query(Asset).filter(Asset.event_group_id == group_id).all()
        rem_times = [m.taken_at for m in remaining if isinstance(m.taken_at, datetime)]
        g.start = min(rem_times) if rem_times else None
        g.end = max(rem_times) if rem_times else None
        s.commit()
        return {"new_group_id": new_grp.id}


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
        rows = (
            s.query(Asset)
            .filter(Asset.lat.isnot(None), Asset.lon.isnot(None))
            .order_by(Asset.taken_at.asc())
            .all()
        )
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
