"""Lightweight in-process sliding-window rate limiter (zero Redis dependency)."""

import time
from collections import defaultdict, deque

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

from app.core.config import get_settings


class SlidingWindowRateLimiter:
    def __init__(self) -> None:
        self._buckets: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str, *, limit: int, window_seconds: float = 60.0) -> tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - window_seconds
        dq = self._buckets[key]
        while dq and dq[0] <= cutoff:
            dq.popleft()
        if len(dq) >= limit:
            retry_after = max(1, int(dq[0] + window_seconds - now))
            return False, retry_after
        dq.append(now)
        return True, 0

    def reset(self) -> None:
        self._buckets.clear()


rate_limiter = SlidingWindowRateLimiter()


def _client_ip(request: Request, *, trust_proxy: bool) -> str:
    if trust_proxy:
        fwd = request.headers.get("X-Forwarded-For")
        if fwd:
            return fwd.split(",", 1)[0].strip()
    return request.client.host if request.client else "unknown"


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Apply endpoint-group sliding-window rate limits to auth, QR, and public endpoints."""

    async def dispatch(
        self,
        request: Request,
        call_next: RequestResponseEndpoint,
    ) -> Response:
        settings = get_settings()
        if not settings.rate_limit_enabled:
            return await call_next(request)

        path = request.url.path
        bucket_name: str | None = None
        limit: int = 0
        if path.startswith("/api/v1/auth/") or path.startswith("/api/v1/onboarding/register"):
            bucket_name = "auth"
            limit = settings.rate_limit_auth_per_minute
        elif path.startswith("/api/v1/public/qr/"):
            bucket_name = "qr"
            limit = settings.rate_limit_qr_per_minute
        elif path.startswith("/api/v1/public/"):
            bucket_name = "public"
            limit = settings.rate_limit_public_per_minute

        if bucket_name is None:
            return await call_next(request)

        ip = _client_ip(request, trust_proxy=settings.trust_proxy_headers)
        allowed, retry_after = rate_limiter.check(f"{bucket_name}:{ip}", limit=limit)
        if not allowed:
            request_id = getattr(request.state, "request_id", None)
            return JSONResponse(
                status_code=429,
                headers={"Retry-After": str(retry_after)},
                content={
                    "error": {
                        "code": "rate_limit_exceeded",
                        "message": "Too many requests. Please slow down and try again shortly.",
                        "details": {"retry_after_seconds": retry_after},
                        "request_id": request_id,
                    }
                },
            )
        return await call_next(request)
