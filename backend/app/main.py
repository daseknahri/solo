from pathlib import Path
import logging
import time
from datetime import UTC, datetime

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from .config import ALERT_ON_5XX, ALERT_ON_EXCEPTION, ALERT_SLOW_MS, EXPORTS_DIR, LOGS_DIR, STORAGE_DIR, UPLOADS_DIR
from .database import Base, engine, ensure_schema_compatibility
from .routers import audit, auth, classes, exams, ops, reports, sessions, workflow
from .services.alerts import send_request_alert
from .services.logging_setup import configure_logging
from .services.rate_limit import reset_rate_limits


def create_app() -> FastAPI:
    configure_logging()
    logger = logging.getLogger("teacher_progress")
    app = FastAPI(title="Teacher Progress API", version="0.1.0")
    app.state.started_at = datetime.now(UTC).replace(tzinfo=None)

    STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    reset_rate_limits()
    Base.metadata.create_all(bind=engine)
    ensure_schema_compatibility()
    logger.info("startup.complete", extra={"storage_dir": str(STORAGE_DIR), "logs_dir": str(LOGS_DIR)})

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    @app.middleware("http")
    async def request_logging_middleware(request, call_next):
        started = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception as exc:
            duration_ms = round((time.perf_counter() - started) * 1000, 2)
            logger.exception(
                "request.error",
                extra={"method": request.method, "path": request.url.path},
            )
            if ALERT_ON_EXCEPTION and request.url.path != "/health":
                await send_request_alert(
                    kind="exception",
                    method=request.method,
                    path=request.url.path,
                    status_code=500,
                    duration_ms=duration_ms,
                    error=str(exc),
                )
            raise
        duration_ms = round((time.perf_counter() - started) * 1000, 2)
        logger.info(
            "request.complete",
            extra={
                "method": request.method,
                "path": request.url.path,
                "status_code": response.status_code,
                "duration_ms": duration_ms,
            },
        )
        if request.url.path != "/health":
            if ALERT_ON_5XX and response.status_code >= 500:
                await send_request_alert(
                    kind="http_5xx",
                    method=request.method,
                    path=request.url.path,
                    status_code=response.status_code,
                    duration_ms=duration_ms,
                )
            elif ALERT_SLOW_MS > 0 and duration_ms >= float(ALERT_SLOW_MS):
                await send_request_alert(
                    kind="slow_request",
                    method=request.method,
                    path=request.url.path,
                    status_code=response.status_code,
                    duration_ms=duration_ms,
                )
        return response

    app.include_router(auth.router)
    app.include_router(classes.router)
    app.include_router(sessions.router)
    app.include_router(exams.router)
    app.include_router(reports.router)
    app.include_router(audit.router)
    app.include_router(ops.router)
    app.include_router(workflow.router)
    base = Path(__file__).resolve()
    frontend_candidates = [
        base.parents[2] / "frontend",  # local repo layout
        base.parents[1] / "frontend",  # container layout when frontend copied under /app/frontend
    ]
    frontend_dir = next((path for path in frontend_candidates if path.exists()), None)
    if frontend_dir is not None:
        app.mount("/app", StaticFiles(directory=str(frontend_dir), html=True), name="app-ui")
    return app


app = create_app()
