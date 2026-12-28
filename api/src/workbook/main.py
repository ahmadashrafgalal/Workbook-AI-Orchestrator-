"""ASGI application factory."""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from sqlalchemy import text

import workbook.models  # noqa: F401  (register ORM mappers)
from workbook.core.config import get_settings
from workbook.core.db import dispose_engine, session_factory
from workbook.core.http import install_error_handlers
from workbook.core.logging import configure_logging
from workbook.core.middleware import PublicApiCorsMiddleware, RequestContextMiddleware
from workbook.core.ratelimit import get_rate_limiter
from workbook.infrastructure.llm.http import close_http_client
from workbook.modules.agents.router import router as agents_router
from workbook.modules.apikeys.router import router as apikeys_router
from workbook.modules.audit.router import router as audit_router
from workbook.modules.chat.router import router as chat_router
from workbook.modules.chat.stats import router as stats_router
from workbook.modules.documents.public_router import router as public_documents_router
from workbook.modules.documents.router import router as documents_router
from workbook.modules.identity.router import router as identity_router
from workbook.modules.knowledge.router import router as knowledge_router
from workbook.modules.providers.router import router as providers_router
from workbook.modules.providers.service import ProviderService
from workbook.modules.public_api.router import router as public_router

log = logging.getLogger("workbook")

ROUTERS = (
    identity_router,
    providers_router,
    knowledge_router,
    agents_router,
    apikeys_router,
    chat_router,
    stats_router,
    audit_router,
    documents_router,
    public_documents_router,
    public_router,
)


@asynccontextmanager
async def lifespan(_: FastAPI):
    async with session_factory()() as session:
        await ProviderService(session).bootstrap_local()
        await ProviderService(session).bootstrap_local_ocr()
    log.info("Workbook API started", extra={"version": get_settings().version})
    yield
    await close_http_client()
    await dispose_engine()


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level, settings.log_json)
    docs = settings.enable_api_docs or not settings.is_production
    app = FastAPI(
        title=settings.app_name,
        version=settings.version,
        lifespan=lifespan,
        docs_url="/api/docs" if docs else None,
        redoc_url=None,
        openapi_url="/api/openapi.json" if docs else None,
    )
    if settings.cors_origins:
        app.add_middleware(PublicApiCorsMiddleware, origins=settings.cors_origins)
    app.add_middleware(RequestContextMiddleware)
    install_error_handlers(app)
    for router in ROUTERS:
        app.include_router(router)

    @app.get("/health", include_in_schema=False)
    async def health() -> dict:
        """Liveness: the process is up."""
        return {"status": "ok", "version": settings.version}

    @app.get("/ready", include_in_schema=False)
    async def ready() -> JSONResponse:
        """Readiness: dependencies reachable (used by orchestrators before routing traffic)."""
        checks = {"database": False, "rate_limiter": False}
        try:
            async with session_factory()() as session:
                await session.execute(text("SELECT 1"))
            checks["database"] = True
        except Exception:
            log.warning("Readiness: database unavailable", exc_info=True)
        checks["rate_limiter"] = await get_rate_limiter().ping()
        ok = all(checks.values())
        return JSONResponse({"status": "ok" if ok else "degraded", "checks": checks}, status_code=200 if ok else 503)

    return app


app = create_app()
