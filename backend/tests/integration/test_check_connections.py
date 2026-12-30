"""The `check_connections` command, against a real MongoDB."""

import pytest

from app.cli.check_connections import (
    CheckResult,
    CheckStatus,
    check_database_storage,
    check_email,
    check_mongodb,
    mask_connection_string,
    print_report,
)
from tests.conftest import MONGODB_TEST_URI, build_test_settings

needs_mongodb = pytest.mark.skipif(not MONGODB_TEST_URI, reason="needs MONGODB_TEST_URI")


@needs_mongodb
async def test_mongodb_check_succeeds_against_a_running_server() -> None:
    result = await check_mongodb(build_test_settings())

    assert result.status is CheckStatus.OK


async def test_mongodb_unreachable_server_points_at_network_access() -> None:
    settings = build_test_settings(
        mongodb_uri="mongodb://127.0.0.1:1", mongodb_server_selection_timeout_ms=500
    )

    result = await check_mongodb(settings)

    assert result.status is CheckStatus.FAILED
    assert result.hint and "Network Access" in result.hint


async def test_mongodb_placeholder_uri_is_reported_as_not_filled_in() -> None:
    settings = build_test_settings(mongodb_uri="PASTE_YOUR_ATLAS_CONNECTION_STRING_HERE")

    result = await check_mongodb(settings)

    assert result.status is CheckStatus.FAILED
    assert "not filled in" in result.detail


@needs_mongodb
async def test_storage_check_reports_usage_against_the_limit() -> None:
    result = await check_database_storage(build_test_settings(database_storage_limit_mb=512))

    assert result.status is CheckStatus.OK
    assert "of 512 MB used" in result.detail


@needs_mongodb
async def test_storage_check_warns_when_close_to_the_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Pretend the server reports 9 MB used against a 10 MB limit.
    async def fake_db_stats(*_args: object, **_kwargs: object) -> dict[str, int]:
        return {"dataSize": 9 * 1024 * 1024, "indexSize": 0}

    async def one_database(*_args: object, **_kwargs: object) -> list[str]:
        return ["jobpilot"]

    monkeypatch.setattr("pymongo.asynchronous.database.AsyncDatabase.command", fake_db_stats)
    monkeypatch.setattr(
        "pymongo.asynchronous.mongo_client.AsyncMongoClient.list_database_names", one_database
    )

    result = await check_database_storage(build_test_settings(database_storage_limit_mb=10))

    assert result.status is CheckStatus.WARNING
    assert "90%" in result.detail


async def test_storage_check_is_skipped_when_database_is_unreachable() -> None:
    settings = build_test_settings(
        mongodb_uri="mongodb://127.0.0.1:1", mongodb_server_selection_timeout_ms=500
    )

    result = await check_database_storage(settings)

    assert result.status is CheckStatus.SKIPPED


def test_connection_string_credentials_are_masked() -> None:
    masked = mask_connection_string("mongodb+srv://jobpilot:S3cr3t!@cluster0.abc.mongodb.net/?w=1")

    assert masked == "mongodb+srv://****@cluster0.abc.mongodb.net/?w=1"


def test_report_shows_hints_only_for_problems() -> None:
    lines: list[str] = []

    print_report(
        [
            CheckResult("MongoDB", CheckStatus.OK, "Connected.", "unused hint"),
            CheckResult("Database storage", CheckStatus.WARNING, "450 MB used.", "Plan ahead."),
        ],
        write=lines.append,
    )

    assert lines == [
        "[OK     ] MongoDB: Connected.",
        "[WARNING] Database storage: 450 MB used.",
        "          -> Plan ahead.",
    ]


def test_email_check_is_skipped_for_the_console_backend() -> None:
    assert check_email(build_test_settings()).status is CheckStatus.SKIPPED


def test_email_check_reports_an_unreachable_smtp_server() -> None:
    settings = build_test_settings(
        email_backend="smtp", smtp_host="127.0.0.1", smtp_port=1, smtp_username="me@example.com"
    )

    result = check_email(settings)

    assert result.status is CheckStatus.FAILED
    assert result.hint and "SMTP_HOST" in result.hint
