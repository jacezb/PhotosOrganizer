"""Background job runner: stages with progress, pause/resume/cancel, persisted in the DB.

Jobs run in worker threads. Stage functions must be idempotent: after a restart, jobs that
were running are marked ``interrupted`` and can simply be submitted again.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session, sessionmaker

from photos_organizer.db.models import Job

TERMINAL = {"done", "failed", "cancelled", "interrupted"}
RESTARTABLE = {"failed", "interrupted", "cancelled"}
ACTIVE = {"queued", "running", "paused"}


class JobCancelled(Exception):
    pass


@dataclass
class JobContext:
    """Handed to a stage function to report progress and honour pause/cancel."""

    job_id: int
    _runner: JobRunner
    _resume: threading.Event = field(default_factory=threading.Event)
    _cancel: threading.Event = field(default_factory=threading.Event)

    def __post_init__(self) -> None:
        self._resume.set()

    def report(self, done: int, total: int, current: str | None = None) -> None:
        self._runner._update(self.job_id, done=done, total=total, current=current)

    def checkpoint(self) -> None:
        """Call regularly: blocks while paused, raises JobCancelled when cancelled."""
        while not self._resume.wait(timeout=0.1):
            if self._cancel.is_set():
                break
        if self._cancel.is_set():
            raise JobCancelled


StageFn = Callable[[JobContext], None]


class JobRunner:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._sf = session_factory
        self._stages: dict[str, StageFn] = {}
        self._ctx: dict[int, JobContext] = {}
        self._threads: dict[int, threading.Thread] = {}
        self._current: dict[int, str | None] = {}
        self._lock = threading.Lock()
        self.mark_interrupted()

    def register(self, kind: str, fn: StageFn) -> None:
        self._stages[kind] = fn

    @property
    def kinds(self) -> list[str]:
        return sorted(self._stages)

    def mark_interrupted(self) -> None:
        with self._sf() as s:
            for job in s.query(Job).filter(Job.status.in_(["queued", "running", "paused"])):
                job.status = "interrupted"
            s.commit()

    def has_active_jobs(self, kind: str | None = None) -> bool:
        with self._sf() as s:
            q = s.query(Job).filter(Job.status.in_(ACTIVE))
            if kind is not None:
                q = q.filter(Job.kind == kind)
            return q.first() is not None

    def restart(self, job_id: int) -> tuple[int, str]:
        with self._sf() as s:
            job = s.get(Job, job_id)
            if job is None:
                raise KeyError(job_id)
            kind = job.kind
            status = job.status
        if status not in RESTARTABLE:
            raise ValueError(f"Job {job_id} has status '{status}' and cannot be restarted")
        if kind not in self._stages:
            raise KeyError(kind)
        if self.has_active_jobs(kind=kind):
            raise RuntimeError(f"A '{kind}' job is already running or paused")
        return self.submit(kind), kind

    def submit(self, kind: str) -> int:
        if kind not in self._stages:
            raise KeyError(kind)
        with self._sf() as s:
            job = Job(kind=kind, status="running")
            s.add(job)
            s.commit()
            job_id = job.id
        ctx = JobContext(job_id, self)
        t = threading.Thread(target=self._run, args=(job_id, kind, ctx), daemon=True)
        with self._lock:
            self._ctx[job_id] = ctx
            self._threads[job_id] = t
        t.start()
        return job_id

    def _run(self, job_id: int, kind: str, ctx: JobContext) -> None:
        try:
            self._stages[kind](ctx)
            self._update(job_id, status="done")
        except JobCancelled:
            self._update(job_id, status="cancelled")
        except Exception as exc:  # noqa: BLE001 - recorded on the job
            self._update(job_id, status="failed", error=f"{type(exc).__name__}: {exc}")

    def _update(self, job_id: int, **values: Any) -> None:
        current = values.pop("current", None)
        if current is not None:
            self._current[job_id] = current
        with self._sf() as s:
            job = s.get(Job, job_id)
            if job is None:
                return
            for k, v in values.items():
                setattr(job, k, v)
            s.commit()

    def pause(self, job_id: int) -> None:
        ctx = self._ctx[job_id]
        ctx._resume.clear()
        self._update(job_id, status="paused")

    def resume(self, job_id: int) -> None:
        ctx = self._ctx[job_id]
        self._update(job_id, status="running")
        ctx._resume.set()

    def cancel(self, job_id: int) -> None:
        ctx = self._ctx[job_id]
        ctx._cancel.set()
        ctx._resume.set()

    def wait(self, job_id: int, timeout: float = 10.0) -> None:
        t = self._threads.get(job_id)
        if t:
            t.join(timeout)

    def snapshot(self) -> list[dict[str, Any]]:
        with self._sf() as s:
            jobs = s.query(Job).order_by(Job.id.desc()).limit(50).all()
            return [
                {
                    "id": j.id,
                    "kind": j.kind,
                    "status": j.status,
                    "done": j.done,
                    "total": j.total,
                    "current": self._current.get(j.id),
                    "error": j.error,
                    "created_at": j.created_at.isoformat()
                    if isinstance(j.created_at, datetime)
                    else None,
                }
                for j in jobs
            ]
