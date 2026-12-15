"""Step-level and full-progress reset operations.

Originals in source folders are NEVER modified, moved, or deleted.
"""

from __future__ import annotations

import csv
import os
import shutil
from pathlib import Path
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session, sessionmaker

from photos_organizer.config import PERSISTED_SETTING_FIELDS, Settings, settings_file_path
from photos_organizer.db.models import (
    Asset,
    Description,
    DupGroup,
    DupRule,
    EventGroup,
    File,
    GeocodeCache,
    Job,
    LlmResult,
    PathLabelCache,
    SourceFolder,
)
from photos_organizer.scanning.fs import long_path

ResetStep = Literal[
    "scan",
    "dedup",
    "events",
    "llm",
    "index",
    "path_labels",
    "organize",
    "all",
]

RESET_STEPS: frozenset[str] = frozenset(
    {"scan", "dedup", "events", "llm", "index", "path_labels", "organize", "all"}
)


class ResetOptions(BaseModel):
    clear_hashes: bool = False
    clear_cache: bool = False
    include_rules: bool | None = None
    include_sources: bool = True
    reset_settings: bool = False
    delete_target_files: bool = False


def _clear_dir_contents(directory: Path) -> int:
    if not directory.is_dir():
        return 0
    removed = 0
    for entry in directory.iterdir():
        try:
            if entry.is_dir():
                for _, _, files in os.walk(entry):
                    removed += len(files)
                shutil.rmtree(entry, ignore_errors=True)
            else:
                entry.unlink(missing_ok=True)
                removed += 1
        except OSError:
            continue
    return removed


def _is_strictly_inside(child: Path, parent: Path) -> bool:
    return child != parent and parent in child.parents


def _delete_manifest_copies(target_dir: Path | None, source_paths: list[str]) -> int:
    """Delete ONLY files recorded in <target_dir>/manifest.csv, strictly inside target_dir."""
    if target_dir is None:
        return 0
    target_root = target_dir.resolve()
    manifest = target_root / "manifest.csv"
    if not manifest.is_file():
        return 0

    source_roots = [Path(p).resolve() for p in source_paths]
    deleted = 0
    try:
        with open(long_path(manifest), newline="", encoding="utf-8-sig") as fh:
            reader = csv.DictReader(fh)
            for row in reader:
                tp_raw = (row.get("target_path") or "").strip()
                if not tp_raw:
                    continue
                try:
                    tp = Path(tp_raw).resolve()
                except OSError:
                    continue
                if not _is_strictly_inside(tp, target_root):
                    continue
                if any(tp == sr or sr in tp.parents for sr in source_roots):
                    continue
                lp = long_path(tp)
                if os.path.isfile(lp):
                    try:
                        os.unlink(lp)
                        deleted += 1
                    except OSError:
                        continue
    except OSError:
        return deleted

    try:
        os.unlink(long_path(manifest))
    except OSError:
        pass

    # Prune empty directories under target_root (never target_root itself)
    for dirpath, _dirnames, _filenames in os.walk(long_path(target_root), topdown=False):
        try:
            p = Path(dirpath)
            if p.resolve() == target_root:
                continue
            os.rmdir(dirpath)
        except OSError:
            continue

    return deleted


def _clear_search_tables(engine: Engine, asset_ids: list[int] | None = None) -> None:
    with engine.begin() as conn:
        if asset_ids is None:
            conn.execute(text("DELETE FROM vec_descriptions"))
            conn.execute(text("DELETE FROM fts_descriptions"))
        else:
            for aid in asset_ids:
                conn.execute(text("DELETE FROM vec_descriptions WHERE asset_id = :id"), {"id": aid})
                conn.execute(text("DELETE FROM fts_descriptions WHERE rowid = :id"), {"id": aid})


def _reset_settings_to_defaults(settings: Settings) -> bool:
    path = settings_file_path(settings.data_dir)
    try:
        path.unlink(missing_ok=True)
    except OSError:
        pass
    defaults = Settings(data_dir=settings.data_dir)
    for field in PERSISTED_SETTING_FIELDS:
        setattr(settings, field, getattr(defaults, field))
    return True


def reset_step(
    step: ResetStep,
    engine: Engine,
    sf: sessionmaker[Session],
    settings: Settings,
    options: ResetOptions | None = None,
) -> dict[str, int | bool | str]:
    """Reset a single pipeline step or the entire progress ('all')."""
    opts = options or ResetOptions()
    summary: dict[str, int | bool | str] = {"step": step}

    if step == "scan":
        _clear_search_tables(engine)
        with sf() as s:
            summary["descriptions_cleared"] = s.query(Description).delete()
            summary["llm_results_cleared"] = s.query(LlmResult).delete()
            s.query(Asset).update(
                {Asset.dup_group_id: None, Asset.event_group_id: None},
                synchronize_session=False,
            )
            summary["files_cleared"] = s.query(File).delete()
            summary["assets_cleared"] = s.query(Asset).delete()
            summary["dup_groups_cleared"] = s.query(DupGroup).delete()
            summary["event_groups_cleared"] = s.query(EventGroup).delete()
            s.query(SourceFolder).update(
                {SourceFolder.last_scan_at: None}, synchronize_session=False
            )
            s.commit()
        summary["thumbs_cleared"] = _clear_dir_contents(settings.data_dir / "thumbs")
        summary["reports_cleared"] = _clear_dir_contents(settings.data_dir / "reports")
        return summary

    if step == "dedup":
        include_rules = bool(opts.include_rules) if opts.include_rules is not None else False
        with sf() as s:
            s.query(Asset).update({Asset.dup_group_id: None}, synchronize_session=False)
            summary["dup_groups_cleared"] = s.query(DupGroup).delete()
            if opts.clear_hashes:
                summary["file_hashes_cleared"] = s.query(File).update(
                    {File.sha256: None}, synchronize_session=False
                )
                summary["perceptual_hashes_cleared"] = s.query(Asset).update(
                    {Asset.phash: None, Asset.dhash: None}, synchronize_session=False
                )
            if include_rules:
                summary["rules_cleared"] = s.query(DupRule).delete()
            s.commit()
        return summary

    if step == "events":
        with sf() as s:
            s.query(Asset).update(
                {
                    Asset.event_group_id: None,
                    Asset.country: None,
                    Asset.region: None,
                    Asset.city: None,
                    Asset.place: None,
                    Asset.loc_source: None,
                },
                synchronize_session=False,
            )
            if opts.clear_cache:
                summary["llm_results_cleared"] = s.query(LlmResult).delete()
                summary["geocode_cache_cleared"] = s.query(GeocodeCache).delete()
            else:
                s.query(LlmResult).update(
                    {LlmResult.event_group_id: None}, synchronize_session=False
                )
            summary["event_groups_cleared"] = s.query(EventGroup).delete()
            geo_ids = [
                r[0]
                for r in s.query(Description.asset_id)
                .filter(Description.origin == "geocode")
                .all()
            ]
            if geo_ids:
                summary["descriptions_cleared"] = (
                    s.query(Description)
                    .filter(Description.asset_id.in_(geo_ids))
                    .delete(synchronize_session=False)
                )
            else:
                summary["descriptions_cleared"] = 0
            s.commit()
        if geo_ids:
            _clear_search_tables(engine, geo_ids)
        return summary

    if step == "llm":
        with sf() as s:
            summary["llm_results_cleared"] = s.query(LlmResult).delete()
            summary["assets_cleared"] = (
                s.query(Asset)
                .filter(Asset.loc_source == "llm")
                .update(
                    {
                        Asset.country: None,
                        Asset.region: None,
                        Asset.city: None,
                        Asset.place: None,
                        Asset.loc_source: None,
                    },
                    synchronize_session=False,
                )
            )
            summary["event_groups_reset"] = (
                s.query(EventGroup)
                .filter(EventGroup.status.in_(["llm_done", "review"]))
                .update(
                    {EventGroup.status: "llm_pending", EventGroup.location_json: None},
                    synchronize_session=False,
                )
            )
            llm_desc_ids = [
                r[0]
                for r in s.query(Description.asset_id).filter(Description.origin == "llm").all()
            ]
            if llm_desc_ids:
                summary["descriptions_cleared"] = (
                    s.query(Description)
                    .filter(Description.asset_id.in_(llm_desc_ids))
                    .delete(synchronize_session=False)
                )
            else:
                summary["descriptions_cleared"] = 0
            s.commit()
        if llm_desc_ids:
            _clear_search_tables(engine, llm_desc_ids)
        return summary

    if step == "index":
        _clear_search_tables(engine)
        with sf() as s:
            q = s.query(Description)
            if not opts.clear_cache:
                q = q.filter(Description.origin != "manual")
            summary["descriptions_cleared"] = q.delete(synchronize_session=False)
            s.commit()
        return summary

    if step == "path_labels":
        with sf() as s:
            summary["path_labels_cleared"] = s.query(PathLabelCache).delete()
            s.commit()
        return summary

    if step == "organize":
        deleted = 0
        if opts.delete_target_files:
            with sf() as s:
                source_paths = [x.path for x in s.query(SourceFolder).all()]
            deleted = _delete_manifest_copies(settings.target_dir, source_paths)
        summary["deleted_target_files"] = deleted
        return summary

    # step == "all"
    include_rules = True if opts.include_rules is None else bool(opts.include_rules)
    with sf() as s:
        source_paths = [x.path for x in s.query(SourceFolder).all()]

    if opts.delete_target_files:
        summary["deleted_target_files"] = _delete_manifest_copies(settings.target_dir, source_paths)
    else:
        summary["deleted_target_files"] = 0

    _clear_search_tables(engine)
    with sf() as s:
        summary["descriptions_cleared"] = s.query(Description).delete()
        summary["llm_results_cleared"] = s.query(LlmResult).delete()
        s.query(Asset).update(
            {Asset.dup_group_id: None, Asset.event_group_id: None},
            synchronize_session=False,
        )
        summary["files_cleared"] = s.query(File).delete()
        summary["assets_cleared"] = s.query(Asset).delete()
        summary["dup_groups_cleared"] = s.query(DupGroup).delete()
        summary["event_groups_cleared"] = s.query(EventGroup).delete()
        summary["geocode_cache_cleared"] = s.query(GeocodeCache).delete()
        summary["path_labels_cleared"] = s.query(PathLabelCache).delete()
        summary["jobs_cleared"] = s.query(Job).delete()
        if include_rules:
            summary["rules_cleared"] = s.query(DupRule).delete()
        if opts.include_sources:
            summary["sources_cleared"] = s.query(SourceFolder).delete()
        else:
            s.query(SourceFolder).update(
                {SourceFolder.last_scan_at: None}, synchronize_session=False
            )
            summary["sources_cleared"] = 0
        s.commit()

    summary["thumbs_cleared"] = _clear_dir_contents(settings.data_dir / "thumbs")
    summary["reports_cleared"] = _clear_dir_contents(settings.data_dir / "reports")
    if opts.reset_settings:
        summary["settings_reset"] = _reset_settings_to_defaults(settings)
    else:
        summary["settings_reset"] = False
    return summary
