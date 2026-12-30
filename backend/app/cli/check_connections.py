"""Check MongoDB and email settings in `.env`, and how much database storage is used.

Usage (from the backend folder):

    python -m app.cli.check_connections

Prints OK, WARNING, SKIPPED or FAILED per check, with a hint for the usual
cause. Secrets are never printed. Resume files are stored in MongoDB, so the
storage check is the early warning for the Atlas free tier's 512 MB limit.
Exits with status 1 if any check fails, so it also works in scripts.
"""

import asyncio
import re
import smtplib
import ssl
import sys
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum

from pymongo.errors import ConfigurationError, OperationFailure, PyMongoError

from app.core.config import EmailBackend, Settings, get_settings
from app.db.mongo import create_mongo_client

_MONGO_AUTH_FAILED_CODE = 18
_MONGO_URI_SCHEMES = ("mongodb://", "mongodb+srv://")
# Atlas aborts the TLS handshake this way when the client IP is not on its access list.
_ATLAS_IP_REJECTED_SIGNAL = "TLSV1_ALERT_INTERNAL_ERROR"


class CheckStatus(StrEnum):
    OK = "OK"
    WARNING = "WARNING"
    SKIPPED = "SKIPPED"
    FAILED = "FAILED"


@dataclass(frozen=True, slots=True)
class CheckResult:
    service: str
    status: CheckStatus
    detail: str
    hint: str | None = None


def mask_connection_string(uri: str) -> str:
    """Hide credentials: mongodb+srv://user:pass@host -> mongodb+srv://****@host."""
    return re.sub(r"//[^@/]+@", "//****@", uri)


async def check_mongodb(settings: Settings) -> CheckResult:
    if not settings.mongodb_uri.startswith(_MONGO_URI_SCHEMES):
        return CheckResult(
            "MongoDB",
            CheckStatus.FAILED,
            "MONGODB_URI is not filled in yet.",
            "Paste your Atlas connection string (it starts with mongodb+srv://).",
        )
    target = (
        f"{mask_connection_string(settings.mongodb_uri)} (database '{settings.mongodb_db_name}')"
    )
    client = create_mongo_client(settings)
    try:
        await client[settings.mongodb_db_name].command("ping")
    except OperationFailure as exc:
        if exc.code == _MONGO_AUTH_FAILED_CODE:
            return CheckResult(
                "MongoDB",
                CheckStatus.FAILED,
                f"Authentication failed for {target}.",
                "Check the database user's name and password in MONGODB_URI. Special "
                "characters in the password (@ : / ? # %) must be URL-encoded.",
            )
        return CheckResult("MongoDB", CheckStatus.FAILED, f"{target}: {exc}")
    except ConfigurationError as exc:
        return CheckResult(
            "MongoDB",
            CheckStatus.FAILED,
            f"The connection string is invalid: {exc}",
            "Copy it again from Atlas: Connect > Drivers.",
        )
    except PyMongoError as exc:
        if _ATLAS_IP_REJECTED_SIGNAL in str(exc):
            return CheckResult(
                "MongoDB",
                CheckStatus.FAILED,
                f"Atlas refused this computer's IP address for {target}.",
                "In Atlas > Security > Network Access click 'Add IP Address' > "
                "'Add Current IP Address' (wait about 1 minute for it to apply).",
            )
        return CheckResult(
            "MongoDB",
            CheckStatus.FAILED,
            f"Could not reach {target}.",
            "In Atlas > Network Access, allow your current IP (or 0.0.0.0/0), and check "
            "the cluster is not paused.",
        )
    finally:
        await client.close()
    return CheckResult("MongoDB", CheckStatus.OK, f"Connected to {target}.")


_BYTES_PER_MEGABYTE = 1024 * 1024
_STORAGE_WARNING_RATIO = 0.8
# Databases MongoDB manages itself; they do not count towards our data.
_SYSTEM_DATABASES = frozenset({"admin", "local", "config"})


async def check_database_storage(settings: Settings) -> CheckResult:
    """How much of the cluster's storage allowance is used (all our databases together).

    Resume files live in MongoDB, so this is the number to watch on the free tier.
    """
    service = "Database storage"
    client = create_mongo_client(settings)
    try:
        used_bytes = 0
        for database_name in await client.list_database_names():
            if database_name in _SYSTEM_DATABASES:
                continue
            stats = await client[database_name].command("dbStats")
            used_bytes += int(stats.get("dataSize", 0)) + int(stats.get("indexSize", 0))
    except PyMongoError:
        return CheckResult(service, CheckStatus.SKIPPED, "Database not reachable.")
    finally:
        await client.close()

    limit_mb = settings.database_storage_limit_mb
    used_mb = used_bytes / _BYTES_PER_MEGABYTE
    ratio = used_mb / limit_mb
    detail = f"{used_mb:.1f} MB of {limit_mb} MB used ({ratio:.0%})."
    if ratio >= 1:
        return CheckResult(
            service,
            CheckStatus.FAILED,
            detail,
            "The cluster is full and writes will fail. Delete old data or upgrade the "
            "Atlas cluster, then raise DATABASE_STORAGE_LIMIT_MB.",
        )
    if ratio >= _STORAGE_WARNING_RATIO:
        return CheckResult(
            service,
            CheckStatus.WARNING,
            detail,
            "Approaching the limit. Plan an Atlas upgrade or move resume files to "
            "object storage before uploads start failing.",
        )
    return CheckResult(service, CheckStatus.OK, detail)


_SMTP_TIMEOUT_SECONDS = 15


def check_email(settings: Settings) -> CheckResult:
    """Sign in to the SMTP server and sign out again. No email is sent."""
    service = "Email (SMTP)"
    if settings.email_backend is not EmailBackend.SMTP:
        return CheckResult(
            service,
            CheckStatus.SKIPPED,
            "EMAIL_BACKEND=console: emails are written to the log, not sent.",
        )
    target = f"{settings.smtp_username or 'anonymous'} at {settings.smtp_host}:{settings.smtp_port}"
    step = "connect"
    try:
        with smtplib.SMTP(
            settings.smtp_host, settings.smtp_port, timeout=_SMTP_TIMEOUT_SECONDS
        ) as smtp:
            if settings.smtp_use_starttls:
                step = "starttls"
                smtp.starttls(context=ssl.create_default_context())
            if settings.smtp_username:
                step = "login"
                smtp.login(settings.smtp_username, settings.smtp_password)
    except smtplib.SMTPServerDisconnected:
        if step != "login":
            return CheckResult(
                service,
                CheckStatus.FAILED,
                f"{settings.smtp_host} closed the connection during {step}.",
                "Check SMTP_HOST, SMTP_PORT and SMTP_USE_STARTTLS.",
            )
        return CheckResult(
            service,
            CheckStatus.FAILED,
            f"The server accepted the connection but hung up at sign-in for {target}.",
            "Usually the network blocks SMTP logins (company VPN, antivirus or firewall) or "
            "Google blocked the sign-in. Try another network (e.g. a phone hotspot) and check "
            "the Google account's security alerts. Invites still work: the admin can copy the "
            "invite link.",
        )
    except smtplib.SMTPAuthenticationError:
        return CheckResult(
            service,
            CheckStatus.FAILED,
            f"The server rejected the login for {target}.",
            "For Gmail, SMTP_PASSWORD must be a 16-letter App Password (Google Account > "
            "Security > App passwords; needs 2-Step Verification), not your normal password.",
        )
    except (OSError, smtplib.SMTPException) as exc:
        return CheckResult(
            service,
            CheckStatus.FAILED,
            f"Could not talk to {settings.smtp_host}:{settings.smtp_port} ({type(exc).__name__}).",
            "Check SMTP_HOST and SMTP_PORT (Gmail: smtp.gmail.com and 587 with STARTTLS).",
        )
    return CheckResult(service, CheckStatus.OK, f"Signed in as {target}; no email was sent.")


async def run_all_checks(settings: Settings) -> list[CheckResult]:
    return [
        await check_mongodb(settings),
        await check_database_storage(settings),
        await asyncio.to_thread(check_email, settings),
    ]


def print_report(results: list[CheckResult], write: Callable[[str], object] = print) -> None:
    for result in results:
        write(f"[{result.status.value:<7}] {result.service}: {result.detail}")
        if result.hint and result.status is not CheckStatus.OK:
            write(f"          -> {result.hint}")


def main() -> None:
    results = asyncio.run(run_all_checks(get_settings()))
    print_report(results)
    if any(result.status is CheckStatus.FAILED for result in results):
        sys.exit(1)


if __name__ == "__main__":
    main()
