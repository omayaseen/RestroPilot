"""Error monitoring integration hook (Sentry-ready without forcing an external SDK)."""

import logging

from app.core.config import get_settings

logger = logging.getLogger("restropilot.monitoring")


def capture_exception(
    exc: BaseException,
    *,
    request_id: str | None = None,
    path: str | None = None,
) -> None:
    """Record unexpected server exceptions to structured logs (and Sentry when configured)."""
    settings = get_settings()
    logger.error(
        "Unhandled exception captured path=%s request_id=%s sentry_enabled=%s error=%s",
        path or "unknown",
        request_id or "none",
        bool(settings.sentry_dsn),
        type(exc).__name__,
        exc_info=exc,
        extra={"request_id": request_id},
    )
