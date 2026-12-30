import asyncio
import contextlib
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.core.config import get_settings, validate_production_settings
from app.core.database import engine
from app.core.exceptions import register_exception_handlers
from app.core.logging import (
    RequestContextMiddleware,
    SecurityHeadersMiddleware,
    configure_logging,
)
from app.core.rate_limit import RateLimitMiddleware
from app.modules.orders.expiry import unpaid_order_expiry_loop


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Manage startup and graceful shutdown for shared resources and scheduler."""
    settings = get_settings()
    stop_event = asyncio.Event()
    scheduler_task: asyncio.Task[None] | None = None

    if settings.enable_background_scheduler and settings.app_env != "test":
        scheduler_task = asyncio.create_task(unpaid_order_expiry_loop(stop_event))

    try:
        yield
    finally:
        stop_event.set()
        if scheduler_task is not None:
            scheduler_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await scheduler_task
        await engine.dispose()


def create_app() -> FastAPI:
    settings = get_settings()
    validate_production_settings(settings)
    configure_logging(settings.log_level, settings.log_format)

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        debug=settings.debug,
        docs_url="/docs" if settings.debug else None,
        redoc_url="/redoc" if settings.debug else None,
        lifespan=lifespan,
    )

    app.add_middleware(RequestContextMiddleware)
    app.add_middleware(SecurityHeadersMiddleware, is_production=settings.app_env == "production")
    app.add_middleware(RateLimitMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "Idempotency-Key",
            "X-Request-ID",
            "X-Razorpay-Signature",
            "X-Razorpay-Event-Id",
        ],
    )

    register_exception_handlers(app)
    app.include_router(api_router)

    @app.get("/", tags=["Root"])
    async def root() -> dict[str, str]:
        return {
            "service": settings.app_name,
            "version": settings.app_version,
            "health": "/api/v1/health",
        }

    return app


app = create_app()
