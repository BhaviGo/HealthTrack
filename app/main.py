"""Application factory: wires routes, error handling, static files and DB initialisation."""

import logging
from collections.abc import Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.config import MAX_BODY_BYTES, STATIC_DIR, get_db_path
from app.database import init_db
from app.routes import symptoms

logger = logging.getLogger("healthtrack")


def _utc_now() -> datetime:
    return datetime.now(UTC)


def create_app(db_path: Path | None = None, clock: Callable[[], datetime] | None = None) -> FastAPI:
    """Build an app. Tests pass a temporary db_path and a fixed clock."""

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        init_db(app.state.db_path)
        yield

    app = FastAPI(
        title="HealthTrack API",
        description="Demonstration symptom tracker. Fictional data only; not medical advice.",
        version="1.0.0",
        lifespan=lifespan,
    )
    app.state.db_path = db_path or get_db_path()
    app.state.clock = clock or _utc_now

    @app.middleware("http")
    async def limit_body_size(request: Request, call_next):
        """Reject oversized bodies declared via Content-Length."""
        length = request.headers.get("content-length")
        if length and length.isdigit() and int(length) > MAX_BODY_BYTES:
            return JSONResponse(
                status_code=413, content={"message": "Request body too large.", "errors": []}
            )
        return await call_next(request)

    @app.exception_handler(RequestValidationError)
    async def validation_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        """Uniform 422 envelope; only field names and messages, never the submitted values."""
        errors = [
            {
                "field": ".".join(str(p) for p in err["loc"][1:]) or str(err["loc"][0]),
                "message": err["msg"].removeprefix("Value error, "),
            }
            for err in exc.errors()
        ]
        return JSONResponse(
            status_code=422, content={"message": "Validation failed", "errors": errors}
        )

    @app.exception_handler(Exception)
    async def unexpected_handler(request: Request, exc: Exception) -> JSONResponse:
        """Generic 500; log only the exception type, never request data."""
        logger.error("Unhandled %s on %s %s", type(exc).__name__, request.method, request.url.path)
        return JSONResponse(
            status_code=500, content={"message": "Internal server error.", "errors": []}
        )

    app.include_router(symptoms.router)

    @app.get("/health", tags=["system"], summary="Health check")
    def health() -> dict:
        return {"status": "ok"}

    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    return app


app = create_app()
