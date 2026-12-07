"""Duplicate grouping with 4 configurable criteria:
1) exact_binary: identical file SHA-256
2) different_format: same visual content & resolution, different binary format/encoding
3) different_resolution: same visual content, different resolution (resized)
4) graphical_adjusted: same geometry, adjusted in graphical aspects (brightness/color/filter)
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from pathlib import Path

from PIL import Image
from sqlalchemy.orm import Session, sessionmaker

from photos_organizer.config import DedupSettings, DupKind
from photos_organizer.db.models import Asset, DupGroup, File
from photos_organizer.dedup.bktree import BKTree, hamming
from photos_organizer.dedup.compare import ImageSignature, compare_signatures, compute_signature
from photos_organizer.dedup.hashing import bytes_to_int
from photos_organizer.dedup.video_hash import mean_keyframe_distance
from photos_organizer.scanning.images import load_image, make_thumbnail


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


def _same_resolution(a: Asset, b: Asset) -> bool:
    if not (a.width and a.height and b.width and b.height):
        return True
    return a.width == b.width and a.height == b.height


def _load_signature(
    s: Session,
    asset: Asset,
    cache: dict[int, ImageSignature | None],
    thumbs_dir: Path | None,
) -> ImageSignature | None:
    if asset.id in cache:
        return cache[asset.id]
    sig: ImageSignature | None = None
    if thumbs_dir is not None:
        thumb = thumbs_dir / f"{asset.id}.jpg"
        if not thumb.is_file():
            files = s.query(File).filter(File.asset_id == asset.id, File.kind != "sidecar").all()
            files.sort(key=lambda f: {"photo": 0, "raw": 1, "video": 2}.get(f.kind, 3))
            for f in files:
                try:
                    make_thumbnail(f.path, f.kind, thumb)
                    break
                except Exception:  # noqa: BLE001
                    continue
        if thumb.is_file():
            try:
                with Image.open(thumb) as im:
                    sig = compute_signature(im)
            except Exception:  # noqa: BLE001
                sig = None
    if sig is None:
        files = s.query(File).filter(File.asset_id == asset.id, File.kind != "sidecar").all()
        files.sort(key=lambda f: {"photo": 0, "raw": 1, "video": 2}.get(f.kind, 3))
        for f in files:
            try:
                sig = compute_signature(load_image(f.path, f.kind))
                break
            except Exception:  # noqa: BLE001
                continue
    cache[asset.id] = sig
    return sig


def build_duplicate_groups(
    sf: sessionmaker[Session],
    settings: DedupSettings | None = None,
    *,
    thumbs_dir: Path | None = None,
    checkpoint: Callable[[], None] = lambda: None,
    on_progress: Callable[[int, int, str], None] = lambda d, t, m: None,
) -> dict[str, int]:
    """Detect duplicate groups according to `settings.enabled_criteria`. Idempotent."""
    cfg = settings or DedupSettings()
    enabled = {DupKind(k) for k in cfg.enabled_criteria}
    counts: dict[str, int] = {k.value: 0 for k in DupKind}

    with sf() as s:
        for a in s.query(Asset):
            a.dup_group_id = None
        s.query(DupGroup).delete()
        s.commit()

        if not enabled:
            return counts

        assets = s.query(Asset).order_by(Asset.id).all()
        if not assets:
            return counts

        by_id = {a.id: a for a in assets}
        s.expunge_all()  # release session before long visual comparison loop
        uf = _UnionFind(list(by_id))
        pair_kind: dict[tuple[int, int], DupKind] = {}
        rank = {
            DupKind.EXACT_BINARY: 0,
            DupKind.DIFFERENT_FORMAT: 1,
            DupKind.DIFFERENT_RESOLUTION: 2,
            DupKind.GRAPHICAL_ADJUSTED: 3,
        }

        def link(i: int, j: int, kind: DupKind) -> None:
            if kind not in enabled:
                return
            key = (min(i, j), max(i, j))
            prev = pair_kind.get(key)
            if prev is None or rank[kind] < rank[prev]:
                pair_kind[key] = kind
            uf.union(i, j)

        # 1. Exact binary duplicates: assets sharing any identical file sha256 (excluding sidecars)
        if DupKind.EXACT_BINARY in enabled:
            sha_map: dict[str, list[int]] = defaultdict(list)
            for f in s.query(File).filter(
                File.sha256.isnot(None), File.kind != "sidecar", File.asset_id.isnot(None)
            ):
                assert f.sha256 is not None and f.asset_id is not None
                sha_map[f.sha256].append(f.asset_id)
            for aids in sha_map.values():
                uniq = sorted(set(aids))
                for idx in range(1, len(uniq)):
                    link(uniq[0], uniq[idx], DupKind.EXACT_BINARY)

        need_visual = bool(
            enabled
            & {
                DupKind.DIFFERENT_FORMAT,
                DupKind.DIFFERENT_RESOLUTION,
                DupKind.GRAPHICAL_ADJUSTED,
            }
        )

        if need_visual:
            # 2. Perceptual hash + geometry/content signature matching for photos
            photos = [a for a in assets if a.media_kind == "photo" and a.phash is not None]
            tree = BKTree()
            for a in photos:
                assert a.phash is not None
                tree.add(a.id, bytes_to_int(a.phash))

            sig_cache: dict[int, ImageSignature | None] = {}
            total_photos = len(photos)
            on_progress(0, total_photos, "Comparing visual candidates")
            for idx, a in enumerate(photos, start=1):
                checkpoint()
                if idx % 20 == 0 or idx == total_photos:
                    on_progress(idx, total_photos, "Comparing visual candidates")
                assert a.phash is not None
                pa = bytes_to_int(a.phash)
                da = bytes_to_int(a.dhash) if a.dhash else None
                for other_id, p_dist in tree.query(pa, cfg.phash_max_distance):
                    if other_id <= a.id:
                        continue
                    b = by_id[other_id]
                    if not _aspect_ok(a, b, cfg.aspect_tolerance):
                        continue
                    d_dist = (
                        hamming(da, bytes_to_int(b.dhash)) if (da is not None and b.dhash) else 0
                    )
                    sig_a = _load_signature(s, a, sig_cache, thumbs_dir)
                    sig_b = _load_signature(s, b, sig_cache, thumbs_dir)
                    if sig_a is None or sig_b is None:
                        continue
                    geom_sim, rgb_mae = compare_signatures(sig_a, sig_b)
                    if geom_sim < cfg.geometry_min_similarity:
                        continue  # cropped, flipped, or different scene
                    if rgb_mae <= cfg.content_max_rgb_mae and p_dist <= 6 and d_dist <= 10:
                        kind = (
                            DupKind.DIFFERENT_FORMAT
                            if _same_resolution(a, b)
                            else DupKind.DIFFERENT_RESOLUTION
                        )
                    elif DupKind.GRAPHICAL_ADJUSTED in enabled:
                        kind = DupKind.GRAPHICAL_ADJUSTED
                    else:
                        continue
                    link(a.id, b.id, kind)

            # 3. Video matching: duration within +-2s and mean keyframe distance
            videos = [a for a in assets if a.media_kind == "video" and a.dhash is not None]
            for i in range(len(videos)):
                for j in range(i + 1, len(videos)):
                    va, vb = videos[i], videos[j]
                    if va.duration is not None and vb.duration is not None:
                        if abs(va.duration - vb.duration) > 2.0:
                            continue
                    assert va.dhash is not None and vb.dhash is not None
                    dist = mean_keyframe_distance(va.dhash, vb.dhash)
                    if dist <= 6:
                        kind = (
                            DupKind.DIFFERENT_FORMAT
                            if _same_resolution(va, vb)
                            else DupKind.DIFFERENT_RESOLUTION
                        )
                        link(va.id, vb.id, kind)
                    elif dist <= cfg.phash_max_distance:
                        link(va.id, vb.id, DupKind.GRAPHICAL_ADJUSTED)

        # Materialize groups with >= 2 assets
        clusters: dict[int, list[int]] = defaultdict(list)
        for aid in by_id:
            clusters[uf.find(aid)].append(aid)

        for members in clusters.values():
            if len(members) < 2:
                continue
            members.sort()
            kinds_in_cluster: set[DupKind] = set()
            for idx in range(len(members)):
                for jdx in range(idx + 1, len(members)):
                    k = pair_kind.get((members[idx], members[jdx]))
                    if k:
                        kinds_in_cluster.add(k)
            if not kinds_in_cluster:
                continue
            gkind = max(kinds_in_cluster, key=lambda k: rank[k])
            grp = DupGroup(kind=gkind.value, status="pending")
            s.add(grp)
            s.flush()
            for aid in members:
                row = s.get(Asset, aid)
                if row is not None:
                    row.dup_group_id = grp.id
            counts[gkind.value] += 1

        s.commit()
    return counts
