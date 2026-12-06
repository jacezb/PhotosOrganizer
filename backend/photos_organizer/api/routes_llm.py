"""LLM cost estimate, re-ask, and settings/keyring endpoints."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session, sessionmaker

from photos_organizer.config import DupKind, Settings, get_api_key, set_api_key
from photos_organizer.llm.analyzer import analyze_group, estimate_llm_cost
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
    nominatim_enabled: bool | None = None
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
        "format_map": s.format_map,
        "nominatim_enabled": s.nominatim_enabled,
        "embedding_model": s.embedding_model,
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
    if body.nominatim_enabled is not None:
        s.nominatim_enabled = body.nominatim_enabled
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
    return get_settings(request)


@router.post("/settings/api-key")
def save_api_key(body: ApiKeyBody) -> dict[str, bool]:
    if body.provider not in ("gemini", "openai"):
        raise HTTPException(422, "Provider must be gemini or openai")
    set_api_key(body.provider, body.api_key)
    return {"saved": True}
