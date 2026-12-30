"""Password hashing with Argon2id and the password policy.

Policy follows NIST SP 800-63B: length matters, composition rules do not.
"""

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

MINIMUM_PASSWORD_LENGTH = 10
MAXIMUM_PASSWORD_LENGTH = 128

_password_hasher = PasswordHasher()

# Verified against when the account does not exist, so a failed login costs the
# same time whether or not the email is registered (no user enumeration by timing).
_TIMING_EQUALIZER_HASH = _password_hasher.hash("timing-equalizer-not-a-real-password")


def hash_password(plain_password: str) -> str:
    return _password_hasher.hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    try:
        return _password_hasher.verify(password_hash, plain_password)
    except (VerificationError, InvalidHashError):
        return False


def burn_password_verification_time(plain_password: str) -> None:
    """Spend one verification's worth of time without checking anything real."""
    verify_password(plain_password, _TIMING_EQUALIZER_HASH)


def password_needs_rehash(password_hash: str) -> bool:
    """True when the hash was made with weaker parameters than the current ones."""
    return _password_hasher.check_needs_rehash(password_hash)


def find_password_policy_violation(plain_password: str, email: str) -> str | None:
    """Return a human-readable reason the password is unacceptable, or None."""
    if len(plain_password) < MINIMUM_PASSWORD_LENGTH:
        return f"Password must be at least {MINIMUM_PASSWORD_LENGTH} characters."
    if len(plain_password) > MAXIMUM_PASSWORD_LENGTH:
        return f"Password must be at most {MAXIMUM_PASSWORD_LENGTH} characters."
    if plain_password.strip().lower() == email.strip().lower():
        return "Password must not be your email address."
    if len(set(plain_password)) < 4:
        return "Password is too repetitive."
    return None
