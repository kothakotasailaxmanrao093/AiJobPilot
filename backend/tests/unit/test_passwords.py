from app.core.security.passwords import (
    MINIMUM_PASSWORD_LENGTH,
    find_password_policy_violation,
    hash_password,
    password_needs_rehash,
    verify_password,
)


def test_hash_is_argon2id_and_never_the_plain_password() -> None:
    password_hash = hash_password("correct-horse-battery")

    assert password_hash.startswith("$argon2id$")
    assert "correct-horse-battery" not in password_hash


def test_same_password_hashes_differently_each_time() -> None:
    assert hash_password("correct-horse-battery") != hash_password("correct-horse-battery")


def test_verify_accepts_right_password_and_rejects_wrong_one() -> None:
    password_hash = hash_password("correct-horse-battery")

    assert verify_password("correct-horse-battery", password_hash)
    assert not verify_password("correct-horse-battery!", password_hash)


def test_verify_returns_false_for_malformed_hash_instead_of_raising() -> None:
    assert not verify_password("anything", "not-a-real-hash")


def test_fresh_hash_does_not_need_rehash() -> None:
    assert not password_needs_rehash(hash_password("correct-horse-battery"))


def test_policy_rejects_short_password() -> None:
    violation = find_password_policy_violation("a" * (MINIMUM_PASSWORD_LENGTH - 1), "x@example.com")
    assert violation is not None
    assert str(MINIMUM_PASSWORD_LENGTH) in violation


def test_policy_rejects_password_equal_to_email() -> None:
    assert find_password_policy_violation("Person@Example.com", "person@example.com") is not None


def test_policy_rejects_repetitive_password() -> None:
    assert find_password_policy_violation("abababababab", "x@example.com") is not None


def test_policy_rejects_overlong_password() -> None:
    assert find_password_policy_violation("ab1-" * 40, "x@example.com") is not None


def test_policy_accepts_long_passphrase_without_composition_rules() -> None:
    assert find_password_policy_violation("correct horse battery staple", "x@example.com") is None
