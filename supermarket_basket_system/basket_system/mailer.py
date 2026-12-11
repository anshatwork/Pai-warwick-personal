"""Sending sign-in codes by email.

Two implementations share one method, ``send(to, subject, body)``:

* ``SmtpMailer`` uses the standard-library ``smtplib`` with STARTTLS.
* ``ConsoleMailer`` writes the message to the activity log instead. It is used
  when no SMTP host is configured, so the app can be run and tested on a laptop
  with no mail server. It must never be the mailer of a real deployment,
  because anyone who can read the log can read the codes.

Settings come from environment variables, not config.ini, because they hold a
password that must not be committed:

    BASKET_SMTP_HOST, BASKET_SMTP_PORT (default 587), BASKET_SMTP_USER,
    BASKET_SMTP_PASSWORD, BASKET_SMTP_FROM
"""

from __future__ import annotations

import os
import smtplib
import ssl
from email.message import EmailMessage
from typing import Protocol

from .activity_logger import ActivityLogger


class Mailer(Protocol):
    def send(self, to: str, subject: str, body: str) -> None: ...


class ConsoleMailer:
    def __init__(self, logger: ActivityLogger | None = None) -> None:
        self.logger = logger or ActivityLogger()
        self.sent: list[tuple[str, str, str]] = []  # kept so tests can read the code

    def send(self, to: str, subject: str, body: str) -> None:
        self.sent.append((to, subject, body))
        self.logger.info(f"[console mailer] to={to} subject={subject!r} body={body!r}")


class SmtpMailer:
    def __init__(self, host: str, port: int, user: str | None, password: str | None, sender: str) -> None:
        self.host, self.port, self.user, self.password, self.sender = host, port, user, password, sender

    def send(self, to: str, subject: str, body: str) -> None:
        message = EmailMessage()
        message["From"], message["To"], message["Subject"] = self.sender, to, subject
        message.set_content(body)
        with smtplib.SMTP(self.host, self.port, timeout=15) as smtp:
            smtp.starttls(context=ssl.create_default_context())
            if self.user:
                smtp.login(self.user, self.password or "")
            smtp.send_message(message)


def mailer_from_env(logger: ActivityLogger | None = None) -> Mailer:
    host = os.environ.get("BASKET_SMTP_HOST", "").strip()
    if not host:
        return ConsoleMailer(logger)
    user = os.environ.get("BASKET_SMTP_USER") or None
    return SmtpMailer(host, int(os.environ.get("BASKET_SMTP_PORT", "587")), user,
                      os.environ.get("BASKET_SMTP_PASSWORD"),
                      os.environ.get("BASKET_SMTP_FROM") or user or "no-reply@localhost")
