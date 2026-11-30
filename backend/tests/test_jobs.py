import threading
import time
from pathlib import Path

from photos_organizer.db.models import Job
from photos_organizer.db.session import init_db, make_engine, make_session_factory
from photos_organizer.jobs.runner import JobContext, JobRunner


def make_runner(tmp_path: Path) -> JobRunner:
    engine = make_engine(tmp_path / "j.db")
    init_db(engine)
    return JobRunner(make_session_factory(engine))


def status(r: JobRunner, job_id: int) -> dict:  # type: ignore[type-arg]
    return next(j for j in r.snapshot() if j["id"] == job_id)


def test_job_reports_progress_and_finishes(tmp_path: Path) -> None:
    r = make_runner(tmp_path)

    def stage(ctx: JobContext) -> None:
        for i in range(1, 6):
            ctx.report(i, 5, f"file{i}")

    r.register("count", stage)
    jid = r.submit("count")
    r.wait(jid)
    s = status(r, jid)
    assert (s["status"], s["done"], s["total"]) == ("done", 5, 5)


def test_failure_is_recorded(tmp_path: Path) -> None:
    r = make_runner(tmp_path)

    def boom(ctx: JobContext) -> None:
        raise ValueError("bad")

    r.register("boom", boom)
    jid = r.submit("boom")
    r.wait(jid)
    s = status(r, jid)
    assert s["status"] == "failed" and "bad" in s["error"]


def test_pause_resume_cancel(tmp_path: Path) -> None:
    r = make_runner(tmp_path)
    started = threading.Event()
    ticks: list[int] = []

    def loop(ctx: JobContext) -> None:
        started.set()
        for i in range(1000):
            ctx.checkpoint()
            ticks.append(i)
            time.sleep(0.01)

    r.register("loop", loop)
    jid = r.submit("loop")
    started.wait(2)
    r.pause(jid)
    time.sleep(0.3)
    n = len(ticks)
    time.sleep(0.3)
    assert len(ticks) <= n + 1  # no progress while paused
    assert status(r, jid)["status"] == "paused"
    r.resume(jid)
    time.sleep(0.2)
    assert len(ticks) > n
    r.cancel(jid)
    r.wait(jid)
    assert status(r, jid)["status"] == "cancelled"


def test_running_jobs_are_interrupted_after_restart(tmp_path: Path) -> None:
    engine = make_engine(tmp_path / "j.db")
    init_db(engine)
    sf = make_session_factory(engine)
    with sf() as s:
        s.add(Job(kind="scan", status="running"))
        s.commit()
    r = JobRunner(sf)  # simulates a new process
    assert r.snapshot()[0]["status"] == "interrupted"
