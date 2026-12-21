"""Default location-based naming and deduplication helpers for EventGroups."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from photos_organizer.db.models import EventGroup

_DATE_NAME_RE = re.compile(r"^\d{4}-\d{2}-\d{2}(?: \(\d+\))?$")
_EVENT_ID_NAME_RE = re.compile(r"^Event #\d+(?: \(\d+\))?$")


def _clean(val: object) -> str | None:
    if not isinstance(val, str):
        return None
    s = val.strip()
    return s or None


def location_group_name(
    loc: dict[str, Any] | None,
    *,
    start: datetime | None = None,
    group_id: int | None = None,
) -> str:
    """Build a location-only group name (e.g. 'Rome - Colosseum'), falling back to date or ID."""
    if loc:
        primary = (
            _clean(loc.get("city"))
            or _clean(loc.get("natural_area"))
            or _clean(loc.get("region"))
            or _clean(loc.get("country"))
        )
        secondary = _clean(loc.get("landmark")) or _clean(loc.get("place"))
        if primary and secondary and primary.lower() != secondary.lower():
            return f"{primary} - {secondary}"
        if primary:
            return primary
        if secondary:
            return secondary
    if start is not None:
        return start.strftime("%Y-%m-%d")
    if group_id is not None:
        return f"Event #{group_id}"
    return "Event"


def is_auto_fallback_name(
    name: str | None,
    *,
    start: datetime | None = None,
    group_id: int | None = None,
) -> bool:
    """Return True if *name* is empty or a date/ID fallback that can be upgraded to a location."""
    if not name or not name.strip():
        return True
    s = name.strip()
    if s == "Event":
        return True
    if group_id is not None and s == f"Event #{group_id}":
        return True
    if _EVENT_ID_NAME_RE.match(s):
        return True
    if start is not None and s == start.strftime("%Y-%m-%d"):
        return True
    return bool(_DATE_NAME_RE.match(s))


def deduplicate_group_name(
    s: Session,
    candidate: str,
    *,
    exclude_id: int | None = None,
) -> str:
    """Ensure auto-generated group names do not collide with another EventGroup."""
    q = s.query(EventGroup.name)
    if exclude_id is not None:
        q = q.filter(EventGroup.id != exclude_id)
    existing = {row[0] for row in q.all() if row[0]}
    if candidate not in existing:
        return candidate
    idx = 2
    while f"{candidate} ({idx})" in existing:
        idx += 1
    return f"{candidate} ({idx})"
