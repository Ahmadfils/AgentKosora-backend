"""AgentKosora FastAPI application."""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse

from app.api.correction import router as legacy_correction_router
from app.api.router import api_router
from app.api.routes import health, legacy
from app.config import settings
from app.core.logging import RequestContextMiddleware, setup_logging
from app.core.rag import rag_store
from app.db.session import init_db
from app.mcp.server import mcp_server
from app.services.batch_service import reap_stale_batches

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging()
    if settings.AUTO_CREATE_TABLES:
        try:
            init_db()
        except Exception:  # pragma: no cover - startup resilience
            logger.exception("Database initialization failed")
    reap_stale_batches()
    logger.info(
        "%s %s starting (%s)", settings.APP_NAME, settings.APP_VERSION, settings.ENVIRONMENT
    )
    yield
    rag_store.shutdown()
    mcp_server.shutdown()


app = FastAPI(
    title=settings.APP_NAME,
    description=(
        "API de correction automatique de copies pour AgentKosora : OCR, "
        "évaluation IA par questions, feedback, lots et statistiques."
    ),
    version=settings.APP_VERSION,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(GZipMiddleware, minimum_size=settings.GZIP_MIN_SIZE)
app.add_middleware(RequestContextMiddleware)

app.include_router(health.router)
app.include_router(api_router, prefix="/api/v1")
app.include_router(legacy.router, prefix="/api/v1")
if settings.LEGACY_COMPAT:
    app.include_router(legacy.router)
app.include_router(legacy_correction_router)


@app.get("/", tags=["Health"])
def root() -> dict:
    return {
        "name": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "environment": settings.ENVIRONMENT,
        "docs": "/docs",
        "health": "/healthz",
    }


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    request_id = getattr(request.state, "request_id", None)
    logger.exception("Unhandled error [%s]: %s", request_id, exc)
    detail = "Internal server error" if settings.is_production else str(exc)
    return JSONResponse(status_code=500, content={"detail": detail, "request_id": request_id})
