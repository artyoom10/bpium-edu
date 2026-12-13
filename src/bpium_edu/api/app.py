import time
from uuid import uuid4

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from bpium_edu import __version__
from bpium_edu.api.auth import AuthRateLimit
from bpium_edu.api.auth import router as auth_router
from bpium_edu.api.curriculum import router as curriculum_router
from bpium_edu.api.review import router as review_router
from bpium_edu.api.security import require_api_key
from bpium_edu.core.config import Settings
from bpium_edu.core.logging import LOGGER, configure_logging
from bpium_edu.repositories.postgres import (
    AccessDenied,
    InvalidSession,
    InvalidSubmission,
    PostgresRepository,
    RecordConflict,
    RecordNotFound,
    StorageUnavailable,
)
from bpium_edu.schemas.health import Health, SystemStatus
from bpium_edu.services.semantic import installed


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    configure_logging()
    app = FastAPI(
        title="Bpium Edu API",
        version=__version__,
        docs_url="/docs" if settings.docs_enabled else None,
        redoc_url=None,
        openapi_url="/openapi.json" if settings.docs_enabled else None,
    )
    app.state.settings = settings
    app.state.repository = PostgresRepository(settings)
    app.state.auth_limiter = AuthRateLimit()
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "X-API-Key"],
        allow_credentials=False,
    )

    @app.middleware("http")
    async def request_log(request: Request, call_next):
        request_id = str(uuid4())
        start = time.monotonic()
        body = bytearray()
        async for chunk in request.stream():
            if len(body) + len(chunk) > 16384:
                return JSONResponse(status_code=413, content={"detail": "Request too large"})
            body.extend(chunk)
        request._body = bytes(body)
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        LOGGER.info(
            "http_request",
            extra={
                "request_id": request_id,
                "status": response.status_code,
                "duration_ms": round((time.monotonic() - start) * 1000, 2),
            },
        )
        return response

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        # Default validation responses can include passwords in input values.
        return JSONResponse(
            status_code=422,
            content={
                "detail": [
                    {"loc": error["loc"], "type": error["type"], "msg": error["msg"]}
                    for error in exc.errors()
                ]
            },
        )

    async def storage_error(request: Request, exc: Exception) -> JSONResponse:
        status_code, detail = {
            StorageUnavailable: (503, "Storage unavailable"),
            InvalidSession: (401, "Invalid credentials or expired session"),
            AccessDenied: (403, "Access denied"),
            RecordConflict: (409, "Record already exists or changed"),
            RecordNotFound: (404, "Record not found"),
            InvalidSubmission: (422, "Invalid submission"),
        }[type(exc)]
        return JSONResponse(status_code=status_code, content={"detail": detail})

    for error in (
        StorageUnavailable,
        InvalidSession,
        AccessDenied,
        RecordConflict,
        RecordNotFound,
        InvalidSubmission,
    ):
        app.add_exception_handler(error, storage_error)
    app.include_router(auth_router)
    app.include_router(curriculum_router)
    app.include_router(review_router)

    @app.get("/health", response_model=Health, tags=["health"])
    def health() -> Health:
        """Liveness only: does not imply database/ML/product readiness."""
        return Health(version=__version__)

    def storage_status() -> str:
        if not app.state.repository.configured:
            return "not_configured"
        try:
            app.state.repository.health()
            return "available"
        except (StorageUnavailable, AccessDenied):
            return "unavailable"

    @app.get("/ready", tags=["health"], dependencies=[Depends(require_api_key)])
    def ready() -> JSONResponse:
        state = storage_status()
        return JSONResponse(
            status_code=200 if state == "available" else 503,
            content={"status": "ready" if state == "available" else "not_ready", "storage": state},
        )

    @app.get(
        "/api/v1/status",
        response_model=SystemStatus,
        tags=["system"],
        dependencies=[Depends(require_api_key)],
    )
    def status() -> SystemStatus:
        state = storage_status()
        return SystemStatus(
            ml_mode=settings.ml_mode,
            storage=state,
            learning_available=state == "available",
            semantic_installed=settings.ml_mode == "local" and installed(),
        )

    return app
