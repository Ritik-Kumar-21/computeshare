"""ComputeShare 2.0 FastAPI Coordinator Application."""

import asyncio
from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api import analytics, auth, tasks, worker_execution, workers, ws
from app.core.config import PROJECT_ROOT, get_settings
from app.database.session import SessionLocal, init_db
from app.workers.recovery import scan_and_recover_stale_workers


logger = logging.getLogger("computeshare")


async def _cluster_monitor_loop(stop_event: asyncio.Event) -> None:
    """Periodic background task checking worker heartbeats and recovering unfinished chunks."""
    settings = get_settings()
    interval = max(1, settings.RECOVERY_CHECK_INTERVAL_SECONDS)
    while not stop_event.is_set():
        try:
            db = SessionLocal()
            try:
                scan_and_recover_stale_workers(db)
            finally:
                db.close()
        except Exception as exc:
            logger.exception("Error inside cluster monitor loop: %s", exc)
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=interval)
        except asyncio.TimeoutError:
            pass


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize SQLite schema and launch background heartbeat/recovery monitor."""
    init_db()
    stop_event = asyncio.Event()
    monitor_task = asyncio.create_task(_cluster_monitor_loop(stop_event))
    try:
        yield
    finally:
        stop_event.set()
        monitor_task.cancel()
        try:
            await monitor_task
        except asyncio.CancelledError:
            pass


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="ComputeShare 2.0 Coordinator API",
        description="Distributed computational workload coordinator, scheduler, verifier, and telemetry engine.",
        version=settings.APP_VERSION,
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_origin_regex=settings.CORS_ALLOW_LAN_REGEX,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(auth.router)
    app.include_router(workers.router)
    app.include_router(tasks.router)
    app.include_router(worker_execution.router)
    app.include_router(analytics.router)
    app.include_router(ws.router)

    @app.get("/api/health", tags=["Health"])
    def health_check():
        return {
            "status": "ok",
            "service": settings.APP_NAME,
            "version": settings.APP_VERSION,
            "heartbeat_timeout_seconds": settings.HEARTBEAT_TIMEOUT_SECONDS,
        }

    # Serve built React production bundle from frontend/dist if available
    dist_dir = (PROJECT_ROOT / "frontend" / "dist").resolve()
    index_file = dist_dir / "index.html"
    assets_dir = dist_dir / "assets"
    if index_file.is_file():
        if assets_dir.is_dir():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="frontend-assets")

        @app.get("/{full_path:path}", include_in_schema=False)
        def serve_spa(full_path: str):
            if full_path.startswith("api/") or full_path == "api" or full_path.startswith("ws/"):
                raise HTTPException(status_code=404, detail="Not found")
            candidate = (dist_dir / full_path).resolve()
            if full_path and candidate.is_file() and candidate.is_relative_to(dist_dir):
                return FileResponse(candidate)
            return FileResponse(index_file)

    return app


app = create_app()
