"""Reset endpoints for individual pipeline stages and full progress."""

from __future__ import annotations

from typing import cast

from fastapi import APIRouter, HTTPException, Request

from photos_organizer.jobs.reset import RESET_STEPS, ResetOptions, ResetStep, reset_step

router = APIRouter(prefix="/api/reset", tags=["reset"])


@router.post("/{step}")
def reset_pipeline_step(
    step: str,
    request: Request,
    options: ResetOptions | None = None,
) -> dict[str, int | bool | str]:
    if step not in RESET_STEPS:
        raise HTTPException(404, f"Unknown reset step: {step}")
    if request.app.state.runner.has_active_jobs():
        raise HTTPException(
            409,
            "Cannot reset while a job is running or paused. Cancel active jobs first.",
        )
    return reset_step(
        cast(ResetStep, step),
        request.app.state.engine,
        request.app.state.session_factory,
        request.app.state.settings,
        options,
    )
