from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
ROOT_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    """Application settings loaded from environment variables and .env files."""

    model_config = SettingsConfigDict(
        env_file=(str(ROOT_DIR / ".env"), str(BACKEND_DIR / ".env")),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = "RestroPilot API"
    app_env: Literal["development", "staging", "production", "test"] = "development"
    app_version: str = "0.1.0"
    debug: bool = True
    log_level: str = "INFO"
    log_format: Literal["text", "json"] = "text"
    trust_proxy_headers: bool = False
    demo_mode: bool = False
    sentry_dsn: str | None = None

    # Rate Limiting (in-process sliding window; no Redis required)
    rate_limit_enabled: bool = True
    rate_limit_auth_per_minute: int = Field(default=30, ge=5, le=10000)
    rate_limit_qr_per_minute: int = Field(default=60, ge=5, le=10000)
    rate_limit_public_per_minute: int = Field(default=120, ge=10, le=10000)

    # Background Scheduler
    enable_background_scheduler: bool = True
    unpaid_order_expiry_check_seconds: int = Field(default=60, ge=5, le=3600)

    # Server / CORS
    backend_host: str = "0.0.0.0"
    backend_port: int = 8000
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # PostgreSQL
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str = "restropilot"
    postgres_user: str = "restropilot"
    postgres_password: str = "restropilot_dev_password"
    database_url: str | None = None
    db_pool_size: int = Field(default=10, ge=1)
    db_max_overflow: int = Field(default=20, ge=0)
    db_echo: bool = False

    # JWT Authentication
    jwt_secret_key: str = "change-me-in-production-use-at-least-32-bytes"
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = Field(default=30, ge=1)
    jwt_refresh_token_expire_days: int = Field(default=7, ge=1)

    # Razorpay Payments (Test Mode only in development/verification)
    razorpay_key_id: str = "rzp_test_restropilot_dev"
    razorpay_key_secret: str = "rzp_test_secret_change_me"
    razorpay_webhook_secret: str = "rzp_test_webhook_secret_change_me"
    razorpay_mode: Literal["mock", "live_test"] = "mock"
    online_payment_expiry_minutes: int = Field(default=30, ge=5, le=1440)

    @computed_field
    @property
    def resolved_database_url(self) -> str:
        """Return explicit DATABASE_URL or construct an asyncpg URL from POSTGRES_* vars."""
        if self.database_url:
            return self.database_url
        return (
            f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @computed_field
    @property
    def cors_origin_list(self) -> list[str]:
        """Parse comma-separated CORS origins into a clean list."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


_DEFAULT_JWT_SECRET = "change-me-in-production-use-at-least-32-bytes"
_DEFAULT_RZP_SECRET = "rzp_test_secret_change_me"
_DEFAULT_RZP_WH_SECRET = "rzp_test_webhook_secret_change_me"


def validate_production_settings(settings: Settings) -> None:
    """Fail fast on insecure defaults when APP_ENV=production."""
    if settings.app_env != "production":
        return

    issues: list[str] = []
    if settings.debug:
        issues.append("DEBUG must be false in production.")
    if settings.jwt_secret_key == _DEFAULT_JWT_SECRET or len(settings.jwt_secret_key) < 32:
        issues.append("JWT_SECRET_KEY must be a non-default secret of at least 32 characters.")
    if not settings.cors_origin_list or "*" in settings.cors_origin_list:
        issues.append("CORS_ORIGINS must specify explicit allowed origins (no '*').")
    if settings.razorpay_mode == "live_test":
        if settings.razorpay_key_secret == _DEFAULT_RZP_SECRET:
            issues.append("RAZORPAY_KEY_SECRET must be set in live_test mode.")
        if settings.razorpay_webhook_secret == _DEFAULT_RZP_WH_SECRET:
            issues.append("RAZORPAY_WEBHOOK_SECRET must be set in live_test mode.")
    if issues:
        raise RuntimeError(f"Invalid production configuration: {' '.join(issues)}")


@lru_cache
def get_settings() -> Settings:
    return Settings()
