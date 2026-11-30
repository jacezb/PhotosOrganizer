"""Build searchable text descriptions for every asset (LLM or geocode-based)."""

from __future__ import annotations

import json
from calendar import month_name

from sqlalchemy.orm import Session, sessionmaker

from photos_organizer.db.models import Asset, Description, EventGroup


def build_geocode_description(a: Asset) -> str:
    parts = [p for p in (a.place, a.city, a.region, a.country) if p]
    loc = ", ".join(parts)
    when = ""
    if a.taken_at:
        when = f"{month_name[a.taken_at.month]} {a.taken_at.year}"
    media = "Video" if a.media_kind == "video" else "Photo"
    if loc and when:
        return f"{media} taken in {loc}, {when}."
    if loc:
        return f"{media} taken in {loc}."
    if when:
        return f"{media} taken in {when}."
    return f"{media} with no location metadata."


def ensure_descriptions(sf: sessionmaker[Session]) -> int:
    """Create or refresh descriptions for all assets that don't have manual/LLM ones."""
    updated = 0
    with sf() as s:
        events = {g.id: g for g in s.query(EventGroup).all()}
        for a in s.query(Asset).all():
            existing = s.get(Description, a.id)
            if existing and existing.origin in ("manual", "llm"):
                continue
            # Check if event group has LLM location_json
            text = ""
            origin = "geocode"
            if a.event_group_id and a.event_group_id in events:
                g = events[a.event_group_id]
                if g.location_json and g.status in ("llm_done", "review"):
                    data = json.loads(g.location_json)
                    desc = data.get("scene_description")
                    tags = data.get("tags") or []
                    if desc:
                        text = f"{desc} ({', '.join(tags)})" if tags else desc
                        origin = "llm"
            if not text:
                text = build_geocode_description(a)
            if existing is None:
                s.add(Description(asset_id=a.id, text=text, origin=origin))
                updated += 1
            elif existing.text != text or existing.origin != origin:
                existing.text = text
                existing.origin = origin
                updated += 1
        s.commit()
    return updated
