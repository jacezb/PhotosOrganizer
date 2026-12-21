"""Job endpoints, including a Server-Sent Events progress stream."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from photos_organizer.jobs.runner import JobRunner

router = APIRouter(prefix="/api/jobs", tags=["jobs"])


class JobRequest(BaseModel):
    kind: str


def _runner(request: Request) -> JobRunner:
    runner: JobRunner = request.app.state.runner
    return runner


@router.get("")
def list_jobs(request: Request) -> dict[str, object]:
    r = _runner(request)
    return {"kinds": r.kinds, "jobs": r.snapshot()}


@router.post("", status_code=202)
def start_job(body: JobRequest, request: Request) -> dict[str, int]:
    try:
        return {"id": _runner(request).submit(body.kind)}
    except KeyError:
        raise HTTPException(404, f"Unknown job kind: {body.kind}") from None


@router.post("/{job_id}/restart", status_code=202)
def restart_job(job_id: int, request: Request) -> dict[str, object]:
    r = _runner(request)
    try:
        new_id, kind = r.restart(job_id)
    except KeyError:
        raise HTTPException(404, "Job not found") from None
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from None
    except RuntimeError as exc:
        raise HTTPException(409, str(exc)) from None
    return {"id": new_id, "kind": kind, "restarted_from": job_id}


@router.post("/{job_id}/{action}")
def control_job(job_id: int, action: str, request: Request) -> dict[str, str]:
    r = _runner(request)
    fn = {"pause": r.pause, "resume": r.resume, "cancel": r.cancel}.get(action)
    if fn is None:
        raise HTTPException(404, "Unknown action")
    try:
        fn(job_id)
    except KeyError:
        raise HTTPException(404, "Job not running") from None
    return {"status": "ok"}


@router.get("/stream")
async def stream(request: Request) -> StreamingResponse:
    r = _runner(request)

    async def events() -> AsyncIterator[str]:
        last = ""
        while not await request.is_disconnected():
            data = json.dumps(r.snapshot())
            if data != last:
                yield f"data: {data}\n\n"
                last = data
            await asyncio.sleep(0.5)

    return StreamingResponse(events(), media_type="text/event-stream")
