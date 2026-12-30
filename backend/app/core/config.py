"""Application configuration loaded from environment variables (and `.env` locally).

Every setting has one place to live: this module. Nothing else in the codebase
reads `os.environ` directly, so the full list of knobs is visible here and in
`.env.example`.
"""

from enum import StrEnum
from functools import lru_cache
from typing import Literal, Self

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# The development default secret. Production refuses to start with it.
_DEVELOPMENT_JWT_SECRET = "change-me-in-development-only-this-is-not-a-real-secret"  # noqa: S105
_MINIMUM_PRODUCTION_SECRET_LENGTH = 32


class AppEnvironment(StrEnum):
    """Where the application is running; drives safety checks and defaults."""

    DEVELOPMENT = "development"
    TEST = "test"
    PRODUCTION = "production"


class EmailBackend(StrEnum):
    """How outgoing email is delivered."""

    CONSOLE = "console"
    SMTP = "smtp"


class Settings(BaseSettings):
    """Typed, validated application settings."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: AppEnvironment = AppEnvironment.DEVELOPMENT
    log_level: str = "INFO"
    log_format: Literal["json", "console"] = "console"

    mongodb_uri: str = "mongodb://localhost:27017"
    mongodb_db_name: str = "jobpilot"
    mongodb_server_selection_timeout_ms: int = Field(default=5000, gt=0)

    jwt_secret_key: str = _DEVELOPMENT_JWT_SECRET
    jwt_algorithm: Literal["HS256"] = "HS256"
    jwt_issuer: str = "jobpilot-api"
    jwt_audience: str = "jobpilot-web"
    access_token_ttl_minutes: int = Field(default=15, gt=0, le=60)
    refresh_token_ttl_days: int = Field(default=14, gt=0, le=90)
    password_reset_token_ttl_minutes: int = Field(default=30, gt=0, le=240)
    invitation_ttl_days: int = Field(default=7, gt=0, le=30)

    refresh_cookie_secure: bool = False
    refresh_cookie_samesite: Literal["lax", "strict", "none"] = "lax"

    cors_allowed_origins: str = "http://localhost:5173"
    frontend_base_url: str = "http://localhost:5173"
    enable_api_docs: bool = True
    max_request_body_bytes: int = Field(default=1_048_576, gt=0)
    # Reverse proxies in front of the API; see app/core/client_ip.py.
    trusted_proxy_hops: int = Field(default=0, ge=0, le=5)

    email_backend: EmailBackend = EmailBackend.CONSOLE
    email_from_address: str = "no-reply@example.com"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_use_starttls: bool = True

    # Resume files are stored in MongoDB (GridFS). The Atlas free tier (M0) allows
    # 512 MB in total; the connection check warns as usage approaches this.
    database_storage_limit_mb: int = Field(default=512, gt=0)
    # Per-file and per-user caps keep a handful of users well inside that budget.
    resume_max_file_bytes: int = Field(default=5 * 1024 * 1024, gt=0, le=20 * 1024 * 1024)
    resume_max_per_user: int = Field(default=10, gt=0, le=50)

    # Job discovery (public Greenhouse / Lever job-board APIs).
    job_board_timeout_seconds: float = Field(default=30, gt=0, le=120)
    job_board_max_response_bytes: int = Field(default=25 * 1024 * 1024, gt=0)
    job_source_max_jobs: int = Field(default=1000, gt=0, le=5000)
    job_description_max_chars: int = Field(default=15_000, gt=0, le=50_000)
    # Closed jobs are deleted after this many days to keep the database small.
    closed_job_retention_days: int = Field(default=30, gt=0, le=365)

    # Adzuna job search API (free key from developer.adzuna.com). Empty: off.
    # Searches use users' desired titles and locations; see integrations/job_boards/adzuna.py.
    adzuna_app_id: str = ""
    adzuna_app_key: str = ""
    adzuna_max_searches: int = Field(default=15, gt=0, le=50)
    adzuna_pages_per_search: int = Field(default=1, gt=0, le=5)

    @property
    def adzuna_configured(self) -> bool:
        return bool(self.adzuna_app_id and self.adzuna_app_key)

    # Daily tasks. POST /api/v1/internal/cron runs them when called with this
    # value in the X-Cron-Secret header. Empty turns the endpoint off (404).
    cron_secret: str = ""

    @property
    def is_production(self) -> bool:
        return self.app_env is AppEnvironment.PRODUCTION

    @property
    def cors_origin_list(self) -> list[str]:
        """CORS origins as a list; the env var is a comma-separated string."""
        return [origin.strip() for origin in self.cors_allowed_origins.split(",") if origin.strip()]

    @model_validator(mode="after")
    def _enforce_production_safety(self) -> Self:
        """Refuse to boot production with settings that would be insecure."""
        if not self.is_production:
            return self

        problems: list[str] = []
        if (
            self.jwt_secret_key == _DEVELOPMENT_JWT_SECRET
            or len(self.jwt_secret_key) < _MINIMUM_PRODUCTION_SECRET_LENGTH
        ):
            problems.append(
                f"JWT_SECRET_KEY must be a unique secret of at least "
                f"{_MINIMUM_PRODUCTION_SECRET_LENGTH} characters"
            )
        if not self.refresh_cookie_secure:
            problems.append("REFRESH_COOKIE_SECURE must be true")
        if "*" in self.cors_origin_list:
            problems.append("CORS_ALLOWED_ORIGINS must list explicit origins, not '*'")
        if self.cron_secret and len(self.cron_secret) < _MINIMUM_PRODUCTION_SECRET_LENGTH:
            problems.append(
                f"CRON_SECRET must be at least {_MINIMUM_PRODUCTION_SECRET_LENGTH} characters"
            )
        if self.email_backend is EmailBackend.SMTP and not self.smtp_host:
            problems.append("SMTP_HOST is required when EMAIL_BACKEND=smtp")
        if problems:
            raise ValueError("Unsafe production configuration: " + "; ".join(problems))
        return self


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide settings, read once."""
    return Settings()
