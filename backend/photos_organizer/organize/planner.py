"""Copy planner: maps kept assets to target paths, excludes non-kept duplicates, checks space."""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy.orm import Session, sessionmaker

from photos_organizer.config import Settings
from photos_organizer.db.models import Asset, DupGroup, EventGroup, File, SourceFolder
from photos_organizer.dedup.rules import get_kept_ids, is_resolved
from photos_organizer.llm.path_labels import get_path_labels_map, normalize_rel_dir
from photos_organizer.organize.sanitize import (
    resolve_collision,
    sanitize_filename,
    sanitize_segment,
)
from photos_organizer.organize.template import (
    asset_tokens,
    effective_template,
    render_filename,
    render_template,
)
from photos_organizer.scanning.fs import ext_of


@dataclass
class CopyPlanItem:
    asset_id: int
    file_id: int
    source_path: str
    target_path: str
    size: int
    sha256: str | None
    kind: str


@dataclass
class CopyPlan:
    target_dir: str
    items: list[CopyPlanItem]
    excluded_duplicates: int
    total_bytes: int
    free_bytes: int | None

    @property
    def enough_space(self) -> bool:
        return self.free_bytes is None or self.free_bytes >= self.total_bytes


def build_copy_plan(
    sf: sessionmaker[Session],
    settings: Settings,
) -> CopyPlan:
    if settings.target_dir is None:
        raise ValueError("target_dir is not configured")
    target_root = Path(settings.target_dir)

    items: list[CopyPlanItem] = []
    excluded = 0
    used_paths: set[str] = set()

    tpl = effective_template(
        settings.folder_template,
        use_source_path_context=settings.use_source_path_context,
        position=settings.source_path_position,
    )
    need_path_labels = settings.use_source_path_context or "{source_context}" in tpl
    path_labels = get_path_labels_map(sf) if need_path_labels else {}

    with sf() as s:
        sources = {x.id: x.path for x in s.query(SourceFolder).all()} if need_path_labels else {}
        groups = {g.id: g for g in s.query(DupGroup).all()}
        events = {e.id: e for e in s.query(EventGroup).all()}
        assets = s.query(Asset).order_by(Asset.taken_at.asc(), Asset.id.asc()).all()

        for a in assets:
            if a.dup_group_id and a.dup_group_id in groups:
                g = groups[a.dup_group_id]
                if is_resolved(g):
                    if a.id not in get_kept_ids(g):
                        excluded += 1
                        continue
                else:
                    # Unresolved duplicate group: pick lowest asset id deterministically
                    members = (
                        s.query(Asset.id)
                        .filter(Asset.dup_group_id == g.id)
                        .order_by(Asset.id.asc())
                        .all()
                    )
                    if members and members[0][0] != a.id:
                        excluded += 1
                        continue

            files = s.query(File).filter(File.asset_id == a.id).order_by(File.id).all()
            media = [f for f in files if f.kind != "sidecar"]
            sidecars = [f for f in files if f.kind == "sidecar"]
            if not media:
                continue

            ev = events.get(a.event_group_id) if a.event_group_id else None

            # Map each media file to its own {format} subfolder
            primary_dir: Path | None = None
            primary_stem: str | None = None
            for f in media:
                src_ctx: str | None = None
                if need_path_labels:
                    rel_dir = normalize_rel_dir(f.path, sources.get(f.source_id, ""))
                    src_ctx = path_labels.get(rel_dir)
                orig_p = Path(f.path)
                toks = asset_tokens(
                    a,
                    ext_of(f.path),
                    event=ev,
                    format_map=settings.format_map,
                    source_context=src_ctx,
                    orig_stem=orig_p.stem,
                    use_event_start_date=settings.grouping.use_event_start_date,
                )
                segs = [sanitize_segment(seg) for seg in render_template(tpl, toks)]
                dest_dir = target_root.joinpath(*segs)
                if primary_dir is None:
                    primary_dir = dest_dir
                fname = (
                    render_filename(settings.filename_template, toks, orig_p.suffix)
                    if settings.rename_files
                    else sanitize_filename(orig_p.name)
                )
                dest = resolve_collision(dest_dir / fname, used_paths)
                if primary_stem is None:
                    primary_stem = dest.stem
                items.append(
                    CopyPlanItem(
                        asset_id=a.id,
                        file_id=f.id,
                        source_path=f.path,
                        target_path=str(dest),
                        size=f.size,
                        sha256=f.sha256,
                        kind=f.kind,
                    )
                )

            # Sidecars go next to the primary media file (matching its stem when renamed)
            if primary_dir is not None:
                for sc in sidecars:
                    sc_p = Path(sc.path)
                    sc_name = (
                        f"{primary_stem}{sc_p.suffix}"
                        if (settings.rename_files and primary_stem)
                        else sanitize_filename(sc_p.name)
                    )
                    dest = resolve_collision(primary_dir / sc_name, used_paths)
                    items.append(
                        CopyPlanItem(
                            asset_id=a.id,
                            file_id=sc.id,
                            source_path=sc.path,
                            target_path=str(dest),
                            size=sc.size,
                            sha256=sc.sha256,
                            kind=sc.kind,
                        )
                    )

    total_bytes = sum(it.size for it in items)
    free_bytes: int | None = None
    probe = target_root
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent
    if probe.exists():
        free_bytes = shutil.disk_usage(probe).free

    return CopyPlan(
        target_dir=str(target_root),
        items=items,
        excluded_duplicates=excluded,
        total_bytes=total_bytes,
        free_bytes=free_bytes,
    )
