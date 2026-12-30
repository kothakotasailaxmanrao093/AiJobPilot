"""Outgoing email.

Services depend on the `EmailSender` protocol, never on a provider, so the
provider can change without touching business code.
"""

import asyncio
import logging
import smtplib
import ssl
from dataclasses import dataclass
from email.message import EmailMessage
from typing import Protocol

from app.core.config import EmailBackend, Settings

logger = logging.getLogger(__name__)

_SMTP_TIMEOUT_SECONDS = 15


@dataclass(frozen=True, slots=True)
class OutgoingEmail:
    to_address: str
    subject: str
    text_body: str


class EmailSender(Protocol):
    async def send(self, email: OutgoingEmail) -> None: ...


class ConsoleEmailSender:
    """Development only: writes the email to the log instead of sending it."""

    async def send(self, email: OutgoingEmail) -> None:
        logger.info(
            "email (console backend, not sent)",
            extra={"to": email.to_address, "subject": email.subject, "body": email.text_body},
        )


class SmtpEmailSender:
    """Sends through any SMTP provider (Brevo, SendGrid, Amazon SES, Gmail...)."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    async def send(self, email: OutgoingEmail) -> None:
        message = EmailMessage()
        message["From"] = self._settings.email_from_address
        message["To"] = email.to_address
        message["Subject"] = email.subject
        message.set_content(email.text_body)
        # smtplib is blocking; run it off the event loop.
        await asyncio.to_thread(self._deliver, message)

    def _deliver(self, message: EmailMessage) -> None:
        settings = self._settings
        with smtplib.SMTP(
            settings.smtp_host, settings.smtp_port, timeout=_SMTP_TIMEOUT_SECONDS
        ) as smtp:
            if settings.smtp_use_starttls:
                smtp.starttls(context=ssl.create_default_context())
            if settings.smtp_username:
                smtp.login(settings.smtp_username, settings.smtp_password)
            smtp.send_message(message)


def create_email_sender(settings: Settings) -> EmailSender:
    if settings.email_backend is EmailBackend.SMTP:
        return SmtpEmailSender(settings)
    if settings.is_production:
        logger.warning("EMAIL_BACKEND=console in production: emails will not be delivered")
    return ConsoleEmailSender()
