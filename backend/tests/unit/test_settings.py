import pytest
from pydantic import ValidationError

from app.core.config import AppEnvironment, EmailBackend, Settings

_STRONG_SECRET = "x" * 64


def _production_settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "app_env": AppEnvironment.PRODUCTION,
        "jwt_secret_key": _STRONG_SECRET,
        "refresh_cookie_secure": True,
        "cors_allowed_origins": "https://jobpilot.example.com",
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)  # type: ignore[call-arg]


def test_valid_production_settings_load() -> None:
    settings = _production_settings()

    assert settings.is_production
    assert settings.cors_origin_list == ["https://jobpilot.example.com"]


def test_production_refuses_default_jwt_secret() -> None:
    with pytest.raises(ValidationError, match="JWT_SECRET_KEY"):
        _production_settings(
            jwt_secret_key="change-me-in-development-only-this-is-not-a-real-secret"
        )


def test_production_refuses_short_jwt_secret() -> None:
    with pytest.raises(ValidationError, match="JWT_SECRET_KEY"):
        _production_settings(jwt_secret_key="short")


def test_production_requires_secure_cookie() -> None:
    with pytest.raises(ValidationError, match="REFRESH_COOKIE_SECURE"):
        _production_settings(refresh_cookie_secure=False)


def test_production_refuses_wildcard_cors() -> None:
    with pytest.raises(ValidationError, match="CORS_ALLOWED_ORIGINS"):
        _production_settings(cors_allowed_origins="*")


def test_production_smtp_requires_host() -> None:
    with pytest.raises(ValidationError, match="SMTP_HOST"):
        _production_settings(email_backend=EmailBackend.SMTP, smtp_host="")


def test_cors_origins_are_split_and_trimmed() -> None:
    settings = Settings(_env_file=None, cors_allowed_origins=" https://a.com , https://b.com ,")  # type: ignore[call-arg]

    assert settings.cors_origin_list == ["https://a.com", "https://b.com"]


def test_development_accepts_default_secret() -> None:
    assert Settings(_env_file=None).app_env is AppEnvironment.DEVELOPMENT  # type: ignore[call-arg]
