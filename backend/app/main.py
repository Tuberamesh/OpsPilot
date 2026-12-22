from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from collections.abc import Callable
import uuid

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.agents.runner import InvestigationRunner
from app.api.routes.dashboard import router as dashboard_router
from app.api.routes.admin import router as admin_router
from app.api.routes.audit import router as audit_router
from app.api.routes.auth import router as auth_router
from app.api.routes.health import router as health_router
from app.api.routes.incidents import router as incidents_router
from app.api.routes.investigations import router as investigations_router
from app.api.routes.knowledge import router as knowledge_router
from app.core.config import get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging
from app.core.middleware import (
    RequestSecurityMiddleware,
    RequestSizeLimitMiddleware,
    SecurityHeadersMiddleware,
)
from app.database.connection import get_session_factory
from sqlalchemy.orm import Session
from sqlalchemy.orm.session import sessionmaker


def create_app(
    *,
    session_factory: sessionmaker[Session] | None = None,
    investigation_worker: Callable[[uuid.UUID], None] | None = None,
) -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)
    runner = InvestigationRunner(
        session_factory or get_session_factory(),
        worker=investigation_worker,
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        try:
            yield
        finally:
            runner.shutdown()

    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="Local-first incident investigation and root cause analysis.",
        docs_url=None if settings.is_production else "/docs",
        redoc_url=None if settings.is_production else "/redoc",
        openapi_url=None if settings.is_production else "/openapi.json",
        lifespan=lifespan,
    )
    application.state.investigation_runner = runner
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Accept", "Content-Type"],
    )
    application.add_middleware(RequestSizeLimitMiddleware, max_bytes=settings.max_request_body_size_bytes)
    application.add_middleware(RequestSecurityMiddleware)
    application.add_middleware(SecurityHeadersMiddleware)
    application.include_router(health_router, prefix="/api/v1")
    application.include_router(auth_router, prefix="/api/v1")
    application.include_router(admin_router, prefix="/api/v1")
    application.include_router(audit_router, prefix="/api/v1")
    application.include_router(incidents_router, prefix="/api/v1")
    application.include_router(dashboard_router, prefix="/api/v1")
    application.include_router(investigations_router, prefix="/api/v1")
    application.include_router(knowledge_router, prefix="/api/v1")
    register_exception_handlers(application)
    return application


app = create_app()

