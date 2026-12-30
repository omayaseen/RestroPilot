from datetime import UTC, datetime

from fastapi import APIRouter, Response, status

from app.core.config import get_settings
from app.core.database import check_database_health
from app.modules.health.schemas import DatabaseHealth, HealthResponse, LivenessResponse

router = APIRouter(prefix="/health", tags=["Health"])


@router.get("/live", response_model=LivenessResponse)
async def liveness() -> LivenessResponse:
    """Lightweight liveness probe confirming the API process is responsive."""
    settings = get_settings()
    return LivenessResponse(
        status="ok",
        service=settings.app_name,
        timestamp=datetime.now(UTC),
    )


@router.get(
    "",
    response_model=HealthResponse,
    responses={
        status.HTTP_200_OK: {"description": "Service and database are healthy"},
        status.HTTP_503_SERVICE_UNAVAILABLE: {"description": "Database connectivity check failed"},
    },
)
async def health_check(response: Response) -> HealthResponse:
    """Readiness and dependency health check including PostgreSQL connectivity."""
    settings = get_settings()
    db_ok, latency_ms, db_error = await check_database_health()

    if not db_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return HealthResponse(
        status="ok" if db_ok else "degraded",
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
        database=DatabaseHealth(
            status="healthy" if db_ok else "unhealthy",
            latency_ms=latency_ms,
            error=db_error if settings.debug else ("Database unavailable" if db_error else None),
        ),
        timestamp=datetime.now(UTC),
    )
