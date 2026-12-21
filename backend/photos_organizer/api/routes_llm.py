"""LLM cost estimate, re-ask, and settings/keyring endpoints."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session, sessionmaker

from photos_organizer.config import (
    DEFAULT_FILENAME_TEMPLATE,
    DEFAULT_TEMPLATE,
    DupKind,
    Settings,
    get_api_key,
    save_persisted_settings,
    set_api_key,
)
from photos_organizer.db.models import PathLabelCache
from photos_organizer.llm.analyzer import analyze_group, estimate_llm_cost
from photos_organizer.llm.path_labels import collect_relative_dirs
from photos_organizer.llm.providers import make_provider

router = APIRouter(prefix="/api", tags=["llm"])


def _sf(request: Request) -> sessionmaker[Session]:
    sf: sessionmaker[Session] = request.app.state.session_factory
    return sf


def _settings(request: Request) -> Settings:
    s: Settings = request.app.state.settings
    return s


class SettingsPatch(BaseModel):
    target_dir: str | None = None
    folder_template: str | None = None
    rename_files: bool | None = None
    filename_template: str | None = None
    use_source_path_context: bool | None = None
    source_path_position: str | None = None
    nominatim_enabled: bool | None = None
    grouping_max_gap_days: float | None = None
    grouping_by_meaningful_folder: bool | None = None
    grouping_use_event_start_date: bool | None = None
    llm_provider: str | None = None
    llm_model: str | None = None
    max_requests_per_run: int | None = None
    dedup_enabled_criteria: list[DupKind] | None = None
    dedup_geometry_min_similarity: float | None = None
    dedup_content_max_rgb_mae: float | None = None


class ApiKeyBody(BaseModel):
    provider: str
    api_key: str


@router.get("/llm/estimate")
def llm_estimate(request: Request) -> dict[str, int | str]:
    return estimate_llm_cost(_sf(request), _settings(request))


@router.post("/events/{group_id}/reask")
async def reask_event(group_id: int, request: Request, num_reps: int = 3) -> dict[str, object]:
    settings = _settings(request)
    provider = make_provider(settings)
    try:
        guess, used_cache = await analyze_group(
            _sf(request),
            group_id,
            provider,
            settings,
            num_reps=max(1, min(num_reps, 3)),
            bypass_cache=True,
        )
    except KeyError:
        raise HTTPException(404, "Event group not found") from None
    return {"guess": guess.model_dump(), "used_cache": used_cache}


@router.get("/settings")
def get_settings(request: Request) -> dict[str, object]:
    s = _settings(request)
    return {
        "target_dir": str(s.target_dir) if s.target_dir else None,
        "folder_template": s.folder_template,
        "default_folder_template": DEFAULT_TEMPLATE,
        "rename_files": s.rename_files,
        "filename_template": s.filename_template,
        "default_filename_template": DEFAULT_FILENAME_TEMPLATE,
        "use_source_path_context": s.use_source_path_context,
        "source_path_position": s.source_path_position,
        "format_map": s.format_map,
        "nominatim_enabled": s.nominatim_enabled,
        "embedding_model": s.embedding_model,
        "grouping": s.grouping.model_dump(),
        "dedup": {
            "enabled_criteria": [str(k) for k in s.dedup.enabled_criteria],
            "phash_max_distance": s.dedup.phash_max_distance,
            "geometry_min_similarity": s.dedup.geometry_min_similarity,
            "content_max_rgb_mae": s.dedup.content_max_rgb_mae,
            "aspect_tolerance": s.dedup.aspect_tolerance,
        },
        "llm": s.llm.model_dump(),
        "keys_configured": {
            "gemini": bool(get_api_key("gemini")),
            "openai": bool(get_api_key("openai")),
        },
    }


@router.patch("/settings")
def update_settings(body: SettingsPatch, request: Request) -> dict[str, object]:
    s = _settings(request)
    if body.target_dir is not None:
        from pathlib import Path

        s.target_dir = Path(body.target_dir) if body.target_dir else None
    if body.folder_template is not None:
        s.folder_template = body.folder_template
    if body.rename_files is not None:
        s.rename_files = body.rename_files
    if body.filename_template is not None:
        s.filename_template = body.filename_template
    if body.use_source_path_context is not None:
        s.use_source_path_context = body.use_source_path_context
    if body.source_path_position in ("before_format", "after_format"):
        s.source_path_position = body.source_path_position  # type: ignore[assignment]
    if body.nominatim_enabled is not None:
        s.nominatim_enabled = body.nominatim_enabled
    if body.grouping_max_gap_days is not None:
        s.grouping.max_gap_days = body.grouping_max_gap_days
    if body.grouping_by_meaningful_folder is not None:
        s.grouping.group_by_meaningful_folder = body.grouping_by_meaningful_folder
    if body.grouping_use_event_start_date is not None:
        s.grouping.use_event_start_date = body.grouping_use_event_start_date
    if body.llm_provider is not None:
        s.llm.provider = body.llm_provider  # type: ignore[assignment]
    if body.llm_model is not None:
        s.llm.model = body.llm_model
    if body.max_requests_per_run is not None:
        s.llm.max_requests_per_run = body.max_requests_per_run
    if body.dedup_enabled_criteria is not None:
        s.dedup.enabled_criteria = body.dedup_enabled_criteria
    if body.dedup_geometry_min_similarity is not None:
        s.dedup.geometry_min_similarity = body.dedup_geometry_min_similarity
    if body.dedup_content_max_rgb_mae is not None:
        s.dedup.content_max_rgb_mae = body.dedup_content_max_rgb_mae
    save_persisted_settings(s)
    return get_settings(request)


@router.post("/settings/api-key")
def save_api_key(body: ApiKeyBody) -> dict[str, bool]:
    if body.provider not in ("gemini", "openai"):
        raise HTTPException(422, "Provider must be gemini or openai")
    set_api_key(body.provider, body.api_key)
    return {"saved": True}


class PathLabelPatch(BaseModel):
    rel_dir: str
    label: str | None = None


@router.get("/path-labels")
def list_path_labels(request: Request) -> list[dict[str, object]]:
    sf = _sf(request)
    counts = collect_relative_dirs(sf)
    with sf() as s:
        cached = {r.rel_dir: r for r in s.query(PathLabelCache).all()}
    all_dirs = sorted(set(counts) | set(cached))
    return [
        {
            "rel_dir": rd,
            "file_count": counts.get(rd, 0),
            "label": cached[rd].label if rd in cached else None,
            "origin": cached[rd].origin if rd in cached else "pending",
        }
        for rd in all_dirs
    ]


@router.patch("/path-labels")
def update_path_label(body: PathLabelPatch, request: Request) -> dict[str, object]:
    clean = body.label.strip() if isinstance(body.label, str) else None
    label = clean or None
    with _sf(request)() as s:
        row = s.get(PathLabelCache, body.rel_dir)
        if row is None:
            row = PathLabelCache(rel_dir=body.rel_dir, label=label, origin="manual")
            s.add(row)
        else:
            row.label = label
            row.origin = "manual"
        s.commit()
    return {"rel_dir": body.rel_dir, "label": label, "origin": "manual"}
