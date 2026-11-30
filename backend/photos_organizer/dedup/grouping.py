"""Duplicate grouping using SHA-256 (exact), BK-tree pHash/dHash, and video keyframes."""

from __future__ import annotations

from collections import defaultdict

from sqlalchemy.orm import Session, sessionmaker

from photos_organizer.config import DedupSettings
from photos_organizer.db.models import Asset, DupGroup, File
from photos_organizer.dedup.bktree import BKTree, hamming
from photos_organizer.dedup.hashing import bytes_to_int
from photos_organizer.dedup.video_hash import mean_keyframe_distance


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


def _aspect_ok(a: Asset, b: Asset, tol: float) -> bool:
    if not (a.width and a.height and b.width and b.height):
        return True
    ra = a.width / a.height
    rb = b.width / b.height
    return abs(ra - rb) / max(ra, rb) <= tol


def build_duplicate_groups(
    sf: sessionmaker[Session],
    settings: DedupSettings | None = None,
) -> dict[str, int]:
    """Detect exact, resized/reformatted, and similar duplicate groups. Idempotent."""
    cfg = settings or DedupSettings()
    counts = {"exact": 0, "resized": 0, "similar": 0}

    with sf() as s:
        # Preserve manual decisions by keeping track of manually resolved asset sets?
        # On full re-grouping, clear non-manual groups or rebuild cleanly.
        # To keep it simple and idempotent, preserve manual kept_asset_ids by asset signature
        # if needed, or rebuild pending/auto groups. Here we rebuild all groups cleanly.
        for a in s.query(Asset):
            a.dup_group_id = None
        s.query(DupGroup).delete()
        s.flush()

        assets = s.query(Asset).order_by(Asset.id).all()
        if not assets:
            s.commit()
            return counts

        by_id = {a.id: a for a in assets}
        uf = _UnionFind(list(by_id))
        pair_kind: dict[tuple[int, int], str] = {}

        def link(i: int, j: int, kind: str) -> None:
            key = (min(i, j), max(i, j))
            rank = {"exact": 0, "resized": 1, "similar": 2}
            prev = pair_kind.get(key)
            if prev is None or rank[kind] < rank[prev]:
                pair_kind[key] = kind
            uf.union(i, j)

        # 1. Exact duplicates: assets sharing any identical file sha256 (excluding sidecars)
        sha_map: dict[str, list[int]] = defaultdict(list)
        for f in s.query(File).filter(
            File.sha256.isnot(None), File.kind != "sidecar", File.asset_id.isnot(None)
        ):
            assert f.sha256 is not None and f.asset_id is not None
            sha_map[f.sha256].append(f.asset_id)
        for aids in sha_map.values():
            uniq = sorted(set(aids))
            for idx in range(1, len(uniq)):
                link(uniq[0], uniq[idx], "exact")

        # 2. Perceptual hash matching for photos
        photos = [a for a in assets if a.media_kind == "photo" and a.phash is not None]
        tree = BKTree()
        for a in photos:
            assert a.phash is not None
            tree.add(a.id, bytes_to_int(a.phash))

        for a in photos:
            assert a.phash is not None
            pa = bytes_to_int(a.phash)
            da = bytes_to_int(a.dhash) if a.dhash else None
            for other_id, p_dist in tree.query(pa, cfg.similar_max_distance):
                if other_id <= a.id:
                    continue
                b = by_id[other_id]
                d_dist = hamming(da, bytes_to_int(b.dhash)) if (da is not None and b.dhash) else 0
                if (
                    p_dist <= cfg.duplicate_max_distance
                    and d_dist <= cfg.duplicate_max_distance + 4
                ):
                    if _aspect_ok(a, b, cfg.aspect_tolerance):
                        link(a.id, b.id, "resized")
                    else:
                        link(a.id, b.id, "similar")
                elif p_dist <= cfg.similar_max_distance:
                    link(a.id, b.id, "similar")

        # 3. Video matching: duration within +-2s and mean keyframe distance <= duplicate_max_distance
        videos = [a for a in assets if a.media_kind == "video" and a.dhash is not None]
        for i in range(len(videos)):
            for j in range(i + 1, len(videos)):
                va, vb = videos[i], videos[j]
                if va.duration is not None and vb.duration is not None:
                    if abs(va.duration - vb.duration) > 2.0:
                        continue
                assert va.dhash is not None and vb.dhash is not None
                dist = mean_keyframe_distance(va.dhash, vb.dhash)
                if dist <= cfg.duplicate_max_distance:
                    link(va.id, vb.id, "resized")
                elif dist <= cfg.similar_max_distance:
                    link(va.id, vb.id, "similar")

        # Materialize groups with >= 2 assets
        clusters: dict[int, list[int]] = defaultdict(list)
        for aid in by_id:
            clusters[uf.find(aid)].append(aid)

        for members in clusters.values():
            if len(members) < 2:
                continue
            members.sort()
            # Determine group kind: if all pairs are exact -> exact; else resized if any resized else similar
            kinds_in_cluster: set[str] = set()
            for idx in range(len(members)):
                for jdx in range(idx + 1, len(members)):
                    k = pair_kind.get((members[idx], members[jdx]))
                    if k:
                        kinds_in_cluster.add(k)
            if kinds_in_cluster == {"exact"}:
                gkind = "exact"
            elif "resized" in kinds_in_cluster or "exact" in kinds_in_cluster:
                gkind = "resized"
            else:
                gkind = "similar"

            grp = DupGroup(kind=gkind, status="pending")
            s.add(grp)
            s.flush()
            for aid in members:
                by_id[aid].dup_group_id = grp.id
            counts[gkind] += 1

        s.commit()
    return counts
