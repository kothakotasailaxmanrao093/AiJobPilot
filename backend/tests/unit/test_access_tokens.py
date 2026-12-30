from datetime import timedelta

import jwt
import pytest

from app.core.clock import utc_now
from app.core.errors import AuthenticationError
from app.core.security.tokens import AccessTokenService, generate_opaque_token, hash_opaque_token
from tests.conftest import build_test_settings


@pytest.fixture
def service() -> AccessTokenService:
    return AccessTokenService(build_test_settings())


def _valid_payload(**overrides: object) -> dict[str, object]:
    now = utc_now()
    payload: dict[str, object] = {
        "sub": "user-1",
        "role": "USER",
        "type": "access",
        "iss": "jobpilot-api",
        "aud": "jobpilot-web",
        "iat": now,
        "exp": now + timedelta(minutes=5),
    }
    payload.update(overrides)
    return payload


def test_issued_token_round_trips(service: AccessTokenService) -> None:
    token, expires_at = service.issue("user-1", "USER")

    claims = service.verify(token)

    assert claims.user_id == "user-1"
    assert claims.role == "USER"
    assert abs((claims.expires_at - expires_at).total_seconds()) < 1


def test_expired_token_is_rejected(service: AccessTokenService) -> None:
    secret = build_test_settings().jwt_secret_key
    token = jwt.encode(_valid_payload(exp=utc_now() - timedelta(seconds=1)), secret, "HS256")

    with pytest.raises(AuthenticationError, match="expired"):
        service.verify(token)


def test_token_signed_with_another_secret_is_rejected(service: AccessTokenService) -> None:
    token = jwt.encode(_valid_payload(), "a-completely-different-secret-key-value", "HS256")

    with pytest.raises(AuthenticationError):
        service.verify(token)


def test_unsigned_alg_none_token_is_rejected(service: AccessTokenService) -> None:
    token = jwt.encode(_valid_payload(role="SUPER_ADMIN"), key=None, algorithm="none")

    with pytest.raises(AuthenticationError):
        service.verify(token)


def test_token_for_another_audience_is_rejected(service: AccessTokenService) -> None:
    secret = build_test_settings().jwt_secret_key
    token = jwt.encode(_valid_payload(aud="some-other-app"), secret, "HS256")

    with pytest.raises(AuthenticationError):
        service.verify(token)


def test_token_of_wrong_type_is_rejected(service: AccessTokenService) -> None:
    secret = build_test_settings().jwt_secret_key
    token = jwt.encode(_valid_payload(type="refresh"), secret, "HS256")

    with pytest.raises(AuthenticationError):
        service.verify(token)


def test_tampered_payload_is_rejected(service: AccessTokenService) -> None:
    token, _ = service.issue("user-1", "USER")
    header, _payload, signature = token.split(".")
    forged_payload = jwt.utils.base64url_encode(b'{"sub":"user-2","role":"SUPER_ADMIN"}').decode()

    with pytest.raises(AuthenticationError):
        service.verify(f"{header}.{forged_payload}.{signature}")


def test_opaque_tokens_are_unique_and_hash_deterministically() -> None:
    first, second = generate_opaque_token(), generate_opaque_token()

    assert first != second
    assert len(first) >= 40
    assert hash_opaque_token(first) == hash_opaque_token(first)
    assert hash_opaque_token(first) != first
