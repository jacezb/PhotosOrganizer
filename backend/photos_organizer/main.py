"""FastAPI application entry point."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from photos_organizer import __version__
from photos_organizer.api import (
    routes_duplicates,
    routes_events,
    routes_fs,
    routes_jobs,
    routes_library,
    routes_llm,
    routes_organize,
    routes_reset,
    routes_search,
    routes_sources,
)
from photos_organizer.config import Settings, load_persisted_settings
from photos_organizer.db.session import init_db, make_engine, make_session_factory
from photos_organizer.jobs.pipeline import (
    make_dedup_job,
    make_events_job,
    make_index_job,
    make_llm_job,
    make_organize_job,
    make_path_labels_job,
    make_scan_job,
)
from photos_organizer.jobs.runner import JobRunner


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = load_persisted_settings(settings)
    engine = make_engine(settings.db_path)
    init_db(engine)
    app = FastAPI(title="PhotosOrganizer", version=__version__)
    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = make_session_factory(engine)
    app.state.runner = JobRunner(app.state.session_factory)
    app.state.runner.register("scan", make_scan_job(settings, app.state.session_factory))
    app.state.runner.register("dedup", make_dedup_job(settings, app.state.session_factory))
    app.state.runner.register("events", make_events_job(settings, app.state.session_factory))
    app.state.runner.register("llm", make_llm_job(settings, app.state.session_factory))
    app.state.runner.register(
        "path_labels", make_path_labels_job(settings, app.state.session_factory)
    )
    app.state.runner.register("index", make_index_job(settings, engine, app.state.session_factory))
    app.state.runner.register("organize", make_organize_job(settings, app.state.session_factory))

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    app.include_router(routes_jobs.router)
    app.include_router(routes_fs.router)
    app.include_router(routes_sources.router)
    app.include_router(routes_library.router)
    app.include_router(routes_duplicates.router)
    app.include_router(routes_events.router)
    app.include_router(routes_llm.router)
    app.include_router(routes_search.router)
    app.include_router(routes_organize.router)
    app.include_router(routes_reset.router)

    dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
    if dist.is_dir():  # serve the built UI when present (T8.2 packages it properly)
        app.mount("/", StaticFiles(directory=dist, html=True), name="ui")
    return app


def _default_app() -> FastAPI:
    return create_app()


def run() -> None:
    import uvicorn

    s = Settings()
    uvicorn.run("photos_organizer.main:_default_app", factory=True, host=s.host, port=s.port)
