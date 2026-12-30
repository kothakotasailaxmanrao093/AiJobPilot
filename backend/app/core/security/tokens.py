"""Token primitives.

* Access tokens are short-lived signed JWTs sent as `Authorization: Bearer`.
* Opaque tokens (refresh, password reset) are random strings. Only their
  SHA-256 digest is stored, so a database leak does not leak usable tokens.
"""

import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

import jwt

from app.core.clock import utc_now
from app.core.config import Settings
from app.core.errors import AuthenticationError

_ACCESS_TOKEN_TYPE = "access"  # noqa: S105 - a claim value, not a secret.
_OPAQUE_TOKEN_BYTES = 32


@dataclass(frozen=True, slots=True)
class AccessTokenClaims:
    user_id: str
    role: str
    expires_at: datetime


class AccessTokenService:
    """Issues and verifies access JWTs."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def issue(self, user_id: str, role: str) -> tuple[str, datetime]:
        issued_at = utc_now()
        expires_at = issued_at + timedelta(minutes=self._settings.access_token_ttl_minutes)
        payload = {
            "sub": user_id,
            "role": role,
            "type": _ACCESS_TOKEN_TYPE,
            "iss": self._settings.jwt_issuer,
            "aud": self._settings.jwt_audience,
            "iat": issued_at,
            "exp": expires_at,
            "jti": uuid.uuid4().hex,
        }
        token = jwt.encode(
            payload, self._settings.jwt_secret_key, algorithm=self._settings.jwt_algorithm
        )
        return token, expires_at

    def verify(self, token: str) -> AccessTokenClaims:
        try:
            payload = jwt.decode(
                token,
                self._settings.jwt_secret_key,
                # Pinning the algorithm list blocks "alg: none" and key-confusion attacks.
                algorithms=[self._settings.jwt_algorithm],
                issuer=self._settings.jwt_issuer,
                audience=self._settings.jwt_audience,
                options={"require": ["sub", "exp", "iat", "type", "role"]},
            )
        except jwt.ExpiredSignatureError as exc:
            raise AuthenticationError("Your session has expired.") from exc
        except jwt.InvalidTokenError as exc:
            raise AuthenticationError("Invalid access token.") from exc

        if payload["type"] != _ACCESS_TOKEN_TYPE:
            raise AuthenticationError("Invalid access token.")
        return AccessTokenClaims(
            user_id=str(payload["sub"]),
            role=str(payload["role"]),
            expires_at=datetime.fromtimestamp(payload["exp"], tz=utc_now().tzinfo),
        )


def generate_opaque_token() -> str:
    """A URL-safe random token with 256 bits of entropy."""
    return secrets.token_urlsafe(_OPAQUE_TOKEN_BYTES)


def hash_opaque_token(token: str) -> str:
    """Digest used to store and look up opaque tokens."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
