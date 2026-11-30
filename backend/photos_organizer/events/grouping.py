"""Event grouping: same day, time gap < N h, compatible camera, split at GPS jumps."""

from __future__ import annotations

import math
from datetime import datetime

from sqlalchemy.orm import Session, sessionmaker

from photos_organizer.config import GroupingSettings
from photos_organizer.db.models import Asset, EventGroup


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(min(1.0, math.sqrt(a)))


def _split_on_gps_jumps(chunk: list[Asset], max_km: float) -> list[list[Asset]]:
    """Split a time-contiguous chunk when consecutive GPS-tagged assets jump > max_km."""
    gps_indices = [i for i, a in enumerate(chunk) if a.lat is not None and a.lon is not None]
    if len(gps_indices) < 2:
        return [chunk]
    split_points: list[int] = []
    for k in range(len(gps_indices) - 1):
        i1, i2 = gps_indices[k], gps_indices[k + 1]
        a1, a2 = chunk[i1], chunk[i2]
        assert (
            a1.lat is not None and a1.lon is not None and a2.lat is not None and a2.lon is not None
        )
        if haversine_km(a1.lat, a1.lon, a2.lat, a2.lon) > max_km:
            # Split halfway between the two GPS points
            split_points.append((i1 + i2 + 1) // 2)
    if not split_points:
        return [chunk]
    out: list[list[Asset]] = []
    prev = 0
    for sp in split_points:
        if sp > prev:
            out.append(chunk[prev:sp])
            prev = sp
    if prev < len(chunk):
        out.append(chunk[prev:])
    return out


def build_event_groups(
    sf: sessionmaker[Session],
    settings: GroupingSettings | None = None,
) -> int:
    """Partition assets into EventGroups. Idempotent; returns number of groups created."""
    cfg = settings or GroupingSettings()
    with sf() as s:
        for a in s.query(Asset):
            a.event_group_id = None
        s.query(EventGroup).delete()
        s.flush()

        assets = s.query(Asset).order_by(Asset.taken_at.asc(), Asset.id.asc()).all()
        if not assets:
            s.commit()
            return 0

        dated = [a for a in assets if a.taken_at is not None]
        undated = [a for a in assets if a.taken_at is None]

        chunks: list[list[Asset]] = []
        cur: list[Asset] = []
        for a in dated:
            assert a.taken_at is not None
            if not cur:
                cur.append(a)
                continue
            prev = cur[-1]
            assert prev.taken_at is not None
            gap_s = (a.taken_at - prev.taken_at).total_seconds()
            same_day = a.taken_at.date() == prev.taken_at.date()
            cam_changed = bool(a.camera and prev.camera and a.camera != prev.camera)
            if (
                not same_day
                or gap_s > cfg.max_gap_hours * 3600
                or (cam_changed and gap_s > cfg.camera_gap_minutes * 60)
            ):
                chunks.append(cur)
                cur = [a]
            else:
                cur.append(a)
        if cur:
            chunks.append(cur)

        final_groups: list[list[Asset]] = []
        for ch in chunks:
            final_groups.extend(_split_on_gps_jumps(ch, cfg.gps_split_km))
        if undated:
            final_groups.append(undated)

        for members in final_groups:
            times = [m.taken_at for m in members if isinstance(m.taken_at, datetime)]
            grp = EventGroup(
                start=min(times) if times else None,
                end=max(times) if times else None,
                status="llm_pending",
            )
            s.add(grp)
            s.flush()
            for m in members:
                m.event_group_id = grp.id
        s.commit()
        return len(final_groups)
