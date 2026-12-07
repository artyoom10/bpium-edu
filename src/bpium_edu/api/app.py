import secrets
import time
from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import APIKeyHeader

from bpium_edu import __version__
from bpium_edu.core.config import Settings
from bpium_edu.core.logging import LOGGER, configure_logging
from bpium_edu.schemas.health import Health, SystemStatus

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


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
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "X-API-Key"],
        allow_credentials=False,
    )

    @app.middleware("http")
    async def request_log(request: Request, call_next):
        request_id = str(uuid4())
        start = time.monotonic()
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

    async def require_api_key(key: str | None = Depends(api_key_header)) -> None:
        expected = settings.api_token.get_secret_value() if settings.api_token else ""
        if expected and not secrets.compare_digest(key or "", expected):
            raise HTTPException(status_code=401, detail="Invalid API key")

    @app.get("/health", response_model=Health, tags=["health"])
    async def health() -> Health:
        """Liveness only: does not imply database/ML/product readiness."""
        return Health(version=__version__)

    @app.get("/ready", tags=["health"], dependencies=[Depends(require_api_key)])
    async def ready() -> JSONResponse:
        return JSONResponse(
            status_code=503,
            content={"status": "not_ready", "reason": "storage_not_configured"},
        )

    @app.get(
        "/api/v1/status",
        response_model=SystemStatus,
        tags=["system"],
        dependencies=[Depends(require_api_key)],
    )
    async def status() -> SystemStatus:
        return SystemStatus(ml_mode=settings.ml_mode)

    return app
