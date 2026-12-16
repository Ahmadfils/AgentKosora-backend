"""Liveness and readiness endpoints."""

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.config import settings
from app.core.email import email_enabled
from app.core.llm import llm_client
from app.core.ocr import ocr_available
from app.core.rag import rag_store
from app.db.session import check_database
from app.mcp.server import mcp_server

router = APIRouter(tags=["Health"])


@router.get("/healthz")
def healthz() -> dict:
    return {
        "status": "ok",
        "version": settings.APP_VERSION,
        "environment": settings.ENVIRONMENT,
    }


@router.get("/readyz", response_model=None)
def readyz() -> dict | JSONResponse:
    database_ok = check_database()
    payload = {
        "status": "ok" if database_ok else "degraded",
        "version": settings.APP_VERSION,
        "environment": settings.ENVIRONMENT,
        "database": database_ok,
        "llm": llm_client.status(),
        "ocr": {
            "available": ocr_available(),
            "languages": settings.OCR_LANGUAGES,
        },
        "rag": rag_store.status(),
        "email": {"brevo_enabled": email_enabled()},
        "agents": mcp_server.get_agent_status()["total_agents"],
    }
    if not database_ok:
        return JSONResponse(status_code=503, content=payload)
    return payload
