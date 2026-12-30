from unittest.mock import AsyncMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app


@pytest.mark.asyncio
async def test_liveness_endpoint() -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/api/v1/health/live")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert "service" in body
    assert "X-Request-ID" in response.headers


@pytest.mark.asyncio
async def test_health_endpoint_healthy_database() -> None:
    with patch(
        "app.modules.health.router.check_database_health",
        new=AsyncMock(return_value=(True, 1.25, None)),
    ):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get("/api/v1/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["database"]["status"] == "healthy"
    assert body["database"]["latency_ms"] == 1.25


@pytest.mark.asyncio
async def test_health_endpoint_unhealthy_database() -> None:
    with patch(
        "app.modules.health.router.check_database_health",
        new=AsyncMock(return_value=(False, None, "connection refused")),
    ):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get("/api/v1/health")

    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "degraded"
    assert body["database"]["status"] == "unhealthy"


@pytest.mark.asyncio
async def test_not_found_returns_unified_error_envelope() -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/api/v1/does-not-exist")

    assert response.status_code == 404
    body = response.json()
    assert body["error"]["code"] == "http_404"
    assert body["error"]["request_id"] == response.headers["X-Request-ID"]
