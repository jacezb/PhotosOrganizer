"""Duplicate decision rule engine: criteria ordering, saved rules, auto-apply."""

from __future__ import annotations

import json
from enum import StrEnum

from pydantic import BaseModel
from sqlalchemy.orm import Session, sessionmaker

from photos_organizer.config import DupKind
from photos_organizer.db.models import Asset, DupGroup, DupRule, File
from photos_organizer.scanning.fs import ext_of

_LEGACY_KIND_MAP: dict[str, list[str]] = {
    "exact": [DupKind.EXACT_BINARY.value],
    "resized": [DupKind.DIFFERENT_FORMAT.value, DupKind.DIFFERENT_RESOLUTION.value],
    "similar": [DupKind.GRAPHICAL_ADJUSTED.value],
}

DEFAULT_FORMAT_ORDER = [
    "pef",
    "cr2",
    "cr3",
    "nef",
    "arw",
    "dng",
    "orf",
    "rw2",
    "raf",
    "heic",
    "heif",
    "png",
    "tif",
    "tiff",
    "jpg",
    "jpeg",
    "mp4",
    "mov",
]


class Criterion(StrEnum):
    HIGHEST_RESOLUTION = "highest_resolution"
    LARGEST_FILE = "largest_file"
    PREFERRED_FORMAT = "preferred_format"
    HAS_GPS = "has_gps"
    RICHEST_METADATA = "richest_metadata"
    OLDEST_TAKEN = "oldest_taken"
    PREFERRED_FOLDER = "preferred_folder"
    SHORTEST_PATH = "shortest_path"


class DupRuleConfig(BaseModel):
    name: str
    applies_to: list[DupKind]
    criteria: list[Criterion]
    auto_apply: bool = True
    preferred_formats: list[str] = DEFAULT_FORMAT_ORDER
    preferred_folders: list[str] = []


def is_resolved(g: DupGroup) -> bool:
    """Return True if the group has been resolved (including resolved with 0 kept)."""
    return g.kept_asset_ids_json is not None or g.kept_asset_id is not None


def get_kept_ids(g: DupGroup) -> set[int]:
    """Return the set of kept asset IDs for a DupGroup (supports 0, 1, or multiple)."""
    if g.kept_asset_ids_json is not None:
        return {int(x) for x in json.loads(g.kept_asset_ids_json)}
    if g.kept_asset_id is not None:
        return {g.kept_asset_id}
    return set()


def excluded_duplicate_asset_ids(s: Session) -> set[int]:
    """Return asset IDs in resolved duplicate groups that were NOT selected to keep."""
    resolved_kept: dict[int, set[int]] = {}
    for g in s.query(DupGroup).all():
        if is_resolved(g):
            resolved_kept[g.id] = get_kept_ids(g)
    if not resolved_kept:
        return set()
    excluded: set[int] = set()
    for aid, dgid in (
        s.query(Asset.id, Asset.dup_group_id).filter(Asset.dup_group_id.isnot(None)).all()
    ):
        if dgid in resolved_kept and aid not in resolved_kept[dgid]:
            excluded.add(aid)
    return excluded


def _expand_applies_to(raw: list[str]) -> set[str]:
    out: set[str] = set()
    for item in raw:
        out.update(_LEGACY_KIND_MAP.get(item, [item]))
    return out


def _asset_score(
    a: Asset,
    files: list[File],
    criteria: list[Criterion],
    preferred_formats: list[str],
    preferred_folders: list[str],
) -> tuple[object, ...]:
    """Return a sort key where HIGHER is better (so we pick max)."""
    res = (a.width or 0) * (a.height or 0)
    total_size = sum(f.size for f in files if f.kind != "sidecar")
    exts = [ext_of(f.path) for f in files if f.kind != "sidecar"]
    fmt_rank = -999
    for e in exts:
        if e in preferred_formats:
            fmt_rank = max(fmt_rank, -preferred_formats.index(e))
    has_gps = 1 if (a.lat is not None and a.lon is not None) else 0
    meta_richness = sum(len(json.loads(f.meta_json or "{}")) for f in files if f.kind != "sidecar")
    oldest = -(a.taken_at.timestamp()) if a.taken_at else float("-inf")
    folder_rank = -999
    for idx, pref in enumerate(preferred_folders):
        if any(f.path.lower().startswith(pref.lower()) for f in files):
            folder_rank = -idx
            break
    shortest = -min((len(f.path) for f in files), default=9999)

    mapping: dict[Criterion, object] = {
        Criterion.HIGHEST_RESOLUTION: res,
        Criterion.LARGEST_FILE: total_size,
        Criterion.PREFERRED_FORMAT: fmt_rank,
        Criterion.HAS_GPS: has_gps,
        Criterion.RICHEST_METADATA: meta_richness,
        Criterion.OLDEST_TAKEN: oldest,
        Criterion.PREFERRED_FOLDER: folder_rank,
        Criterion.SHORTEST_PATH: shortest,
    }
    return tuple(mapping[c] for c in criteria) + (-a.id,)


def suggest_keeper(
    members: list[tuple[Asset, list[File]]],
    criteria: list[Criterion] | None = None,
    preferred_formats: list[str] | None = None,
    preferred_folders: list[str] | None = None,
) -> int:
    """Return the asset_id recommended to keep."""
    crit = criteria or [
        Criterion.HIGHEST_RESOLUTION,
        Criterion.PREFERRED_FORMAT,
        Criterion.HAS_GPS,
        Criterion.RICHEST_METADATA,
        Criterion.LARGEST_FILE,
    ]
    fmts = preferred_formats or DEFAULT_FORMAT_ORDER
    folders = preferred_folders or []
    best_asset, _ = max(
        members,
        key=lambda pair: _asset_score(pair[0], pair[1], crit, fmts, folders),
    )
    return best_asset.id


def apply_rules(sf: sessionmaker[Session], *, only_pending: bool = True) -> int:
    """Apply saved auto_apply rules to duplicate groups. Returns count of resolved groups."""
    resolved = 0
    with sf() as s:
        rules = s.query(DupRule).filter(DupRule.auto_apply.is_(True)).order_by(DupRule.id).all()
        if not rules:
            return 0
        q = s.query(DupGroup)
        if only_pending:
            q = q.filter(DupGroup.status == "pending")
        groups = q.all()
        for grp in groups:
            if grp.status == "manual":
                continue
            members_assets = s.query(Asset).filter(Asset.dup_group_id == grp.id).all()
            if not members_assets:
                continue
            members = [
                (a, s.query(File).filter(File.asset_id == a.id).all()) for a in members_assets
            ]
            for r in rules:
                applies = _expand_applies_to(json.loads(r.applies_to))
                if grp.kind not in applies:
                    continue
                raw_crit = json.loads(r.criteria)
                # criteria can be list[str] or dict with criteria/preferred_formats/preferred_folders
                if isinstance(raw_crit, dict):
                    crit = [Criterion(c) for c in raw_crit.get("criteria", [])]
                    fmts = raw_crit.get("preferred_formats", DEFAULT_FORMAT_ORDER)
                    folders = raw_crit.get("preferred_folders", [])
                else:
                    crit = [Criterion(c) for c in raw_crit]
                    fmts = DEFAULT_FORMAT_ORDER
                    folders = []
                winner = suggest_keeper(members, crit, fmts, folders)
                grp.kept_asset_id = winner
                grp.kept_asset_ids_json = json.dumps([winner])
                grp.status = "auto"
                grp.rule_id = r.id
                resolved += 1
                break
        s.commit()
    return resolved
