"""Organize preview and execution endpoints."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session, sessionmaker

from photos_organizer.config import Settings
from photos_organizer.organize.planner import build_copy_plan
from photos_organizer.organize.template import template_ends_with_format

router = APIRouter(prefix="/api/organize", tags=["organize"])


def _sf(request: Request) -> sessionmaker[Session]:
    sf: sessionmaker[Session] = request.app.state.session_factory
    return sf


def _settings(request: Request) -> Settings:
    s: Settings = request.app.state.settings
    return s


class PreviewRequest(BaseModel):
    target_dir: str | None = None
    folder_template: str | None = None
    use_source_path_context: bool | None = None
    rename_files: bool | None = None
    filename_template: str | None = None


@router.post("/preview")
def preview_organize(body: PreviewRequest, request: Request) -> dict[str, object]:
    base = _settings(request)
    effective = base.model_copy()
    if body.target_dir:
        effective.target_dir = Path(body.target_dir)
    if body.folder_template:
        effective.folder_template = body.folder_template
    if body.use_source_path_context is not None:
        effective.use_source_path_context = body.use_source_path_context
    if body.rename_files is not None:
        effective.rename_files = body.rename_files
    if body.filename_template:
        effective.filename_template = body.filename_template
    if effective.target_dir is None:
        raise HTTPException(422, "target_dir is not set (configure it in Settings or pass it)")

    plan = build_copy_plan(_sf(request), effective)
    folder_counts: dict[str, int] = defaultdict(int)
    for it in plan.items:
        rel_dir = str(Path(it.target_path).parent.relative_to(effective.target_dir))
        folder_counts[rel_dir] += 1

    sample_files = [
        str(Path(it.target_path).relative_to(effective.target_dir)) for it in plan.items[:10]
    ]

    return {
        "target_dir": plan.target_dir,
        "folder_template": effective.folder_template,
        "format_is_last": template_ends_with_format(effective.folder_template),
        "file_count": len(plan.items),
        "excluded_duplicates": plan.excluded_duplicates,
        "total_bytes": plan.total_bytes,
        "free_bytes": plan.free_bytes,
        "enough_space": plan.enough_space,
        "sample_files": sample_files,
        "folders": [{"folder": k, "count": v} for k, v in sorted(folder_counts.items())[:200]],
    }


@router.post("/execute", status_code=202)
def execute_organize(request: Request) -> dict[str, int]:
    s = _settings(request)
    if s.target_dir is None:
        raise HTTPException(422, "target_dir is not set")
    runner = request.app.state.runner
    return {"id": runner.submit("organize")}
