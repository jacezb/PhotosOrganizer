"""Event grouping: date-indexed proximity (max_gap_days) + meaningful ancestor folder."""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from datetime import datetime

from sqlalchemy.orm import Session, sessionmaker

from photos_organizer.config import GroupingSettings
from photos_organizer.db.models import Asset, EventGroup, File, PathLabelCache, SourceFolder
from photos_organizer.events.folder_key import meaningful_folder_key
from photos_organizer.llm.path_labels import normalize_rel_dir


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(min(1.0, math.sqrt(a)))


class _UnionFind:
    def __init__(self, items: list[int]) -> None:
        self.parent = {x: x for x in items}

    def find(self, x: int) -> int:
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[rb] = ra


def _split_on_gps_jumps(chunk: list[Asset], max_km: float) -> list[list[Asset]]:
    """Split a time-ordered chunk when consecutive GPS-tagged assets jump > max_km."""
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
    """Partition assets into EventGroups using date proximity + meaningful folders. Idempotent."""
    cfg = settings or GroupingSettings()
    max_gap_s = cfg.max_gap_days * 86400.0

    with sf() as s:
        for a in s.query(Asset):
            a.event_group_id = None
        s.query(EventGroup).delete()
        s.flush()

        assets = s.query(Asset).order_by(Asset.taken_at.asc(), Asset.id.asc()).all()
        if not assets:
            s.commit()
            return 0

        by_id = {a.id: a for a in assets}
        uf = _UnionFind(list(by_id))

        # 1. Date-indexed proximity: union consecutive dated photos within max_gap_days
        dated = [a for a in assets if a.taken_at is not None]
        for idx in range(1, len(dated)):
            prev, cur = dated[idx - 1], dated[idx]
            assert prev.taken_at is not None and cur.taken_at is not None
            if (cur.taken_at - prev.taken_at).total_seconds() <= max_gap_s:
                uf.union(prev.id, cur.id)

        # 2. Meaningful source directory grouping
        asset_folder: dict[int, str] = {}
        if cfg.group_by_meaningful_folder:
            sources = {x.id: x.path for x in s.query(SourceFolder).all()}
            cached_labels = {r.rel_dir: r.label for r in s.query(PathLabelCache).all()}
            folder_buckets: dict[str, list[int]] = defaultdict(list)

            for f in s.query(File).filter(File.asset_id.isnot(None), File.kind != "sidecar"):
                assert f.asset_id is not None
                if f.asset_id in asset_folder:
                    continue
                rd = normalize_rel_dir(f.path, sources.get(f.source_id, ""))
                key = meaningful_folder_key(rd, cached_labels)
                if key:
                    asset_folder[f.asset_id] = key
                    folder_buckets[key.lower()].append(f.asset_id)

            for aids in folder_buckets.values():
                for idx in range(1, len(aids)):
                    uf.union(aids[0], aids[idx])

        # 3. Materialize components; split non-folder components on large GPS jumps
        components: dict[int, list[Asset]] = defaultdict(list)
        for a in assets:
            components[uf.find(a.id)].append(a)

        final_groups: list[tuple[list[Asset], str | None]] = []
        for members in components.values():
            members.sort(key=lambda a: (a.taken_at or datetime.max, a.id))
            folder_names = [asset_folder[m.id] for m in members if m.id in asset_folder]
            distinct_folders = {fn.lower() for fn in folder_names}
            if len(distinct_folders) == 1:
                # Single named trip folder: keep all photos together (don't split on GPS jumps)
                common_name: str | None = Counter(folder_names).most_common(1)[0][0]
                final_groups.append((members, common_name))
            else:
                common_name = Counter(folder_names).most_common(1)[0][0] if folder_names else None
                for sub in _split_on_gps_jumps(members, cfg.gps_split_km):
                    final_groups.append((sub, common_name))

        final_groups.sort(
            key=lambda pair: (
                min((m.taken_at for m in pair[0] if m.taken_at is not None), default=datetime.max),
                pair[0][0].id,
            )
        )

        for members, name in final_groups:
            times = [m.taken_at for m in members if isinstance(m.taken_at, datetime)]
            grp = EventGroup(
                name=name,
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
