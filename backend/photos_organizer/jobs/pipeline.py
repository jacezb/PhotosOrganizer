"""Pipeline stages registered as job kinds."""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from photos_organizer.config import DupKind, Settings
from photos_organizer.db.models import SourceFolder
from photos_organizer.dedup.grouping import build_duplicate_groups
from photos_organizer.dedup.hashing import compute_asset_perceptual_hashes, compute_file_hashes
from photos_organizer.dedup.rules import apply_rules
from photos_organizer.events.grouping import build_event_groups
from photos_organizer.events.propagation import geocode_gps_assets, propagate_group_locations
from photos_organizer.geo.nominatim import NominatimClient
from photos_organizer.jobs.runner import JobContext, StageFn
from photos_organizer.llm.analyzer import analyze_pending_groups
from photos_organizer.llm.path_labels import extract_missing_path_labels
from photos_organizer.llm.providers import make_provider
from photos_organizer.metadata.exif import find_exiftool
from photos_organizer.organize.executor import execute_copy_plan
from photos_organizer.organize.planner import build_copy_plan
from photos_organizer.reports.originals import write_inventory, write_move_script
from photos_organizer.scanning.assets import build_assets, extract_metadata
from photos_organizer.scanning.scanner import scan_source
from photos_organizer.search.embedder import make_embedder
from photos_organizer.search.index import index_descriptions


def inventory_path(settings: Settings) -> Path:
    return settings.data_dir / "reports" / "originals_inventory.csv"


def make_scan_job(settings: Settings, sf: sessionmaker[Session]) -> StageFn:
    """Scan folders → metadata → assets → originals inventory. Idempotent and incremental."""

    def run(ctx: JobContext) -> None:
        with sf() as s:
            source_ids = [x.id for x in s.query(SourceFolder).order_by(SourceFolder.id)]
        skip = [str(settings.target_dir)] if settings.target_dir else []
        ctx.report(0, 0, "Scanning folders")
        for sid in source_ids:
            scan_source(
                sf,
                sid,
                skip_dirs=skip,
                checkpoint=ctx.checkpoint,
                on_progress=lambda n, p: ctx.report(n, 0, f"Scanning: {p}"),
            )
        ctx.checkpoint()
        exiftool = find_exiftool(settings.exiftool_path)
        extract_metadata(
            sf,
            exiftool,
            checkpoint=ctx.checkpoint,
            on_progress=lambda d, t: ctx.report(d, t, "Reading metadata"),
        )
        ctx.report(0, 0, "Building assets")
        build_assets(sf)
        ctx.report(0, 0, "Writing originals inventory")
        inv = inventory_path(settings)
        write_inventory(sf, inv)
        write_move_script(inv.with_name("move_originals_to_backup.ps1"), inv)

    return run


def make_dedup_job(settings: Settings, sf: sessionmaker[Session]) -> StageFn:
    """Compute SHA-256 + perceptual hashes, group duplicates, and apply saved rules."""

    def run(ctx: JobContext) -> None:
        ctx.report(0, 0, "Computing file hashes")
        compute_file_hashes(
            sf,
            checkpoint=ctx.checkpoint,
            on_progress=lambda d, t: ctx.report(d, t, "Hashing files"),
        )
        ctx.checkpoint()
        if set(settings.dedup.enabled_criteria) - {DupKind.EXACT_BINARY}:
            ctx.report(0, 0, "Computing perceptual hashes")
            compute_asset_perceptual_hashes(
                sf,
                checkpoint=ctx.checkpoint,
                on_progress=lambda d, t: ctx.report(d, t, "Perceptual hashing"),
            )
            ctx.checkpoint()
        ctx.report(0, 0, "Grouping duplicates")
        build_duplicate_groups(
            sf,
            settings.dedup,
            thumbs_dir=settings.data_dir / "thumbs",
            checkpoint=ctx.checkpoint,
            on_progress=lambda d, t, m: ctx.report(d, t, m),
        )
        apply_rules(sf, only_pending=True)
        inv = inventory_path(settings)
        write_inventory(sf, inv)

    return run


def make_events_job(settings: Settings, sf: sessionmaker[Session]) -> StageFn:
    """Reverse-geocode GPS photos, group into events, and propagate GPS inside groups."""

    def run(ctx: JobContext) -> None:
        ctx.report(0, 3, "Reverse geocoding GPS photos")
        nom = NominatimClient(sf) if settings.nominatim_enabled else None
        geocode_gps_assets(sf, nominatim=nom)
        ctx.checkpoint()
        ctx.report(1, 3, "Grouping into events")
        build_event_groups(sf, settings.grouping)
        ctx.checkpoint()
        ctx.report(2, 3, "Propagating locations within events")
        propagate_group_locations(sf, settings.grouping)
        ctx.report(3, 3, "Done")

    return run


def make_llm_job(settings: Settings, sf: sessionmaker[Session]) -> StageFn:
    """Analyze GPS-less event groups with the configured vision LLM provider."""

    def run(ctx: JobContext) -> None:
        provider = make_provider(settings)
        analyze_pending_groups(
            sf,
            provider,
            settings,
            checkpoint=ctx.checkpoint,
            on_progress=lambda d, t, m: ctx.report(d, t, f"AI: {m}"),
        )

    return run


def make_index_job(settings: Settings, engine: Engine, sf: sessionmaker[Session]) -> StageFn:
    """Build missing descriptions and index embeddings + FTS5 for search."""

    def run(ctx: JobContext) -> None:
        ctx.report(0, 1, "Indexing descriptions and embeddings")
        embedder = make_embedder(settings.embedding_model)
        n = index_descriptions(engine, sf, embedder)
        ctx.report(n, n, "Done")

    return run


def make_organize_job(settings: Settings, sf: sessionmaker[Session]) -> StageFn:
    """Copy kept assets into the semantic folder structure without duplicates."""

    def run(ctx: JobContext) -> None:
        ctx.report(0, 0, "Planning copy")
        plan = build_copy_plan(sf, settings)
        execute_copy_plan(
            plan,
            checkpoint=ctx.checkpoint,
            on_progress=lambda d, t, p: ctx.report(d, t, f"Copying: {p}"),
        )

    return run


def make_path_labels_job(settings: Settings, sf: sessionmaker[Session]) -> StageFn:
    """Extract meaningful folder labels from relative source paths via LLM."""

    def run(ctx: JobContext) -> None:
        provider = make_provider(settings)
        extract_missing_path_labels(
            sf,
            provider,
            checkpoint=ctx.checkpoint,
            on_progress=lambda d, t, m: ctx.report(d, t, f"Path labels: {m}"),
        )

    return run
